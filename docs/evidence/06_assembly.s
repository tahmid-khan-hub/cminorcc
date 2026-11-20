.text
.balign 16
sum_to:
	endbr64
	movl $0, %eax
	movl $1, %ecx
.p2align 4
.Lbb2:
	cmpl %edi, %ecx
	jg .Lbb4
	addl %ecx, %eax
	addl $1, %ecx
	jmp .Lbb2
.Lbb4:
	ret
.type sum_to, @function
.size sum_to, .-sum_to
/* end function sum_to */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	movl $5, %edi
	callq sum_to
	cmpl $15, %eax
	jnz .Lbb7
	movl $0, %eax
	jmp .Lbb8
.Lbb7:
	movl $1, %eax
.Lbb8:
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
