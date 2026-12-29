(define factorial
  (lambda (number)
    (if (= number 0)
        1
        (* number (factorial (- number 1))))))

(factorial 6)
