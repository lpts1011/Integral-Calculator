;; Compiles the files named in XC_LIST ("source<TAB>object" lines) for the browser, with
;; ECL's own cross-compiler. Runs in FriCAS's build images, which know its macros.
(in-package "CL-USER")
(ignore-errors (ext:package-lock "C" nil))
;; ECL names the initializer of a module after the time; modules.py needs to know the name.
(setf (symbol-function 'c::unique-init-name)
      (lambda (path)
        (with-output-to-string (s)
          (write-string "fri_" s)
          (loop for c across (pathname-name path)
                do (cond ((alphanumericp c) (write-char c s))
                         ((char= c #\-) (write-string "_m" s))
                         (t (format s "_~x" (char-code c))))))))
(defvar *target* (c:read-target-info (ext:getenv "XC_TARGET")))
(setq *compile-verbose* nil *compile-print* nil)
(with-open-file (list (ext:getenv "XC_LIST"))
  (loop for line = (read-line list nil) while line
        do (let* ((*package* (find-package (or (ext:getenv "XC_PACKAGE") "CL-USER")))
                  (tab (position #\Tab line))
                  (source (subseq line 0 tab))
                  (object (subseq line (1+ tab))))
             (handler-bind ((warning #'muffle-warning))
               (handler-case (compile-file source :output-file object :system-p t :target *target*
                                      ;; The modules record it: no folder of this computer.
                                      :source-truename (pathname (file-namestring source)))
                 (error (e) (format t "~&FAILED ~a ~a~%" source e))))
             (unless (probe-file object) (format t "~&FAILED ~a~%" source))
             (finish-output))))
(ext:quit 0)
