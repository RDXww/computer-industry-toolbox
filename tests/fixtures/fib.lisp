(define (fib index)
  (if (< index 2)
      index
      (+ (fib (- index 1)) (fib (- index 2)))))

(fib 10)
