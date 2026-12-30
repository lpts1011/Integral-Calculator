/* FriCAS as a library for the browser: start it, evaluate a line within a time limit. */
#include "modules.h"
#include <emscripten.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* A calculation may use this much memory (bytes). */
#define MOST 6e8
/* More than this in use is collected before the next calculation. */
#define TIDY 1.5e8

/* What FriCAS's cfuns-c.c and sockio-c.c offer; the browser has no sockets. */
int writeablep(char *path) { return access(path, W_OK) == 0; }
int remove_directory(char *path) { return -1; }
int makedir(char *path) { return mkdir(path, 0777); }
int directoryp(char *path) {
  struct stat s;
  if (stat(path, &s)) return -1;
  return S_ISDIR(s.st_mode) ? 1 : 0;
}
int open_server(char *name) { return -2; }
int sock_get_int(int purpose) { return 0; }
int sock_send_int(int purpose, int value) { return 0; }
double sock_get_float(int purpose) { return 0; }
int sock_send_float(int purpose, double value) { return 0; }
int sock_send_string_len(int purpose, char *text, int length) { return 0; }
int sock_get_string_buf(int purpose, char *buffer, int length) { return 0; }
int sock_send_signal(int purpose, int signal) { return 0; }
int server_switch(void) { return 0; }

static double used(void) { return (double)GC_get_heap_size() - GC_get_free_bytes(); }

/* The collector cannot see pointers that WebAssembly keeps in its own registers, so it runs
   only between calculations, when there are none. */
static void collect(void) {
  GC_enable();
  GC_gcollect();
  GC_disable();
}

/* The limits. Nothing can interrupt a running worker from outside, so every so many
   allocations look at the clock, and a calculation that takes too much is left through
   the frame of fri_eval. */
static double deadline = 0;
static long ticks = 0;
static int stopped = 0;
static ecl_frame_ptr outer = 0;

static void look(void) {
  ticks = 20000;
  if (!outer) return;
  if ((deadline && emscripten_get_now() > deadline) || used() > MOST) {
    ecl_frame_ptr frame = outer;
    stopped = 1;
    outer = 0; /* What tidies up on the way out must not be stopped again. */
    ecl_unwind(ecl_process_env(), frame);
  }
}

extern cl_object __real_ecl_cons(cl_object, cl_object);
extern cl_object __real_ecl_alloc_object(cl_type);
extern void *__real_ecl_alloc(cl_index);
extern void *__real_ecl_alloc_atomic(cl_index);

cl_object __wrap_ecl_cons(cl_object a, cl_object b) {
  if (--ticks < 0) look();
  return __real_ecl_cons(a, b);
}
cl_object __wrap_ecl_alloc_object(cl_type type) {
  if (--ticks < 0) look();
  return __real_ecl_alloc_object(type);
}
void *__wrap_ecl_alloc(cl_index size) {
  if ((ticks -= 1 + (long)(size >> 5)) < 0) look();
  return __real_ecl_alloc(size);
}
void *__wrap_ecl_alloc_atomic(cl_index size) {
  if ((ticks -= 1 + (long)(size >> 5)) < 0) look();
  return __real_ecl_alloc_atomic(size);
}

static size_t count = 0;

static int by_name(const void *a, const void *b) {
  return strcmp(((module *)a)->name, ((module *)b)->name);
}

/* (cl-user::web-load name): runs a module's initializer; NIL when the site lacks it. */
static cl_object web_load(cl_object name) {
  char text[80];
  name = si_coerce_to_base_string(name);
  size_t length = name->base_string.fillp;
  if (length >= sizeof text) return ECL_NIL;
  memcpy(text, name->base_string.self, length);
  text[length] = 0;
  module key = {text, 0};
  module *found = bsearch(&key, algebra, count, sizeof(module), by_name);
  if (!found) return ECL_NIL;
  ecl_init_module(OBJNULL, found->init);
  return ECL_T;
}

static const char *PREPARE =
    "(progn"
    /* FriCAS asks for the compiler, which only its developers need. */
    " (push \"CMP\" *modules*) (push \"cmp\" *modules*)"
    " (unless (find-package \"C\") (make-package \"C\"))"
    /* There is nobody to answer the debugger. */
    " (setq ext:*invoke-debugger-hook*"
    "   (function (lambda (c h) (format t \"~&FriCAS: ~a~%\" c) (throw :web-failed nil)))))";

static cl_object web_eval;

EMSCRIPTEN_KEEPALIVE int fri_boot(void) {
  static char *argv[] = {"fricas", 0};
  int ok = 1;
  ecl_set_option(ECL_OPT_TRAP_SIGSEGV, 0);
  ecl_set_option(ECL_OPT_TRAP_SIGFPE, 0);
  ecl_set_option(ECL_OPT_TRAP_SIGINT, 0);
  ecl_set_option(ECL_OPT_HEAP_SIZE, 0);
  cl_boot(1, argv);
  GC_disable();
  while (algebra[count].name) count++;
  qsort(algebra, count, sizeof(module), by_name);
  const cl_env_ptr env = ecl_process_env();
  ECL_CATCH_ALL_BEGIN(env) {
    ecl_def_c_function(ecl_read_from_cstring("CL-USER::WEB-LOAD"),
                       (cl_objectfn_fixed)web_load, 1);
    si_safe_eval(3, ecl_read_from_cstring(PREPARE), ECL_NIL, ECL_NIL);
    for (module *m = interpreter; m->name; m++) ecl_init_module(OBJNULL, m->init);
    web_eval = ecl_read_from_cstring("CL-USER::WEB-EVAL");
    cl_funcall(1, ecl_read_from_cstring("CL-USER::WEB-START"));
  } ECL_CATCH_ALL_IF_CAUGHT {
    ok = 0;
  } ECL_CATCH_ALL_END;
  return ok;
}

/* What FriCAS prints for a line, "TIMEOUT" when it took too much time or memory, or a text
   that starts with "ERROR". The caller frees it. */
EMSCRIPTEN_KEEPALIVE char *fri_eval(const char *text, double seconds) {
  const cl_env_ptr env = ecl_process_env();
  char *answer = 0;
  stopped = 0;
  ticks = 0;
  if (used() > TIDY) collect();
  deadline = seconds > 0 ? emscripten_get_now() + seconds * 1000 : 0;
  ECL_CATCH_ALL_BEGIN(env) {
    outer = env->frs_stack.top;
    cl_object value = cl_funcall(2, web_eval, ecl_make_simple_base_string(text, -1));
    outer = 0;
    value = si_coerce_to_base_string(value);
    answer = malloc(value->base_string.fillp + 1);
    memcpy(answer, value->base_string.self, value->base_string.fillp);
    answer[value->base_string.fillp] = 0;
  } ECL_CATCH_ALL_IF_CAUGHT {
  } ECL_CATCH_ALL_END;
  outer = 0;
  deadline = 0;
  return answer ? answer : strdup(stopped ? "TIMEOUT" : "ERROR");
}

EMSCRIPTEN_KEEPALIVE double fri_heap(void) { return GC_get_heap_size(); }
