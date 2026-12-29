    push 1
loop:
    dup
    print
    dup
    push 5
    sub
    jz done
    push 1
    add
    jmp loop
done:
    pop
    halt
