;; FriCAS in the browser: every module is linked in, and there is no terminal.
(in-package "FRICAS-LISP")

;; To load a module is to run its initializer (runtime.c).
(defun |load_quietly| (file)
  (handler-bind ((warning #'muffle-warning))
    (or (cl-user::web-load (pathname-name (pathname file)))
        (error "Not part of this site: ~a" file))))

(in-package "BOOT")

(defun |loadExposureGroupData| ()
  (if (cl-user::web-load "exposed") '|done| '|failed|))

;; util.lisp's interpsys-image-init and fricas_init, without the socket and the loop.
(defun cl-user::web-start ()
  (setf *package* (find-package "BOOT"))
  (setq $openServerIfTrue nil *load-verbose* nil |$displayStartMsgs| nil)
  (interpsys-image-init nil)
  (|initroot|)
  (setq *GENSYM-COUNTER* 0)
  (|interpsys_restart|)
  (|setOutputAlgebra| '|%initialize%|)
  (setq |$BreakMode| '|throw_reader|)
  t)

(defun cl-user::web-eval (text)
  (let ((*package* (find-package "BOOT")))
    (handler-case (format nil "~{~a~%~}" (|parseAndEvalToStringEqNum| text))
      (error (e) (format nil "ERROR ~a" e)))))
