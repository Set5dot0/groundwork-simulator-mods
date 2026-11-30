.intel_syntax noprefix
.text
.global drive_adapter
.type drive_adapter,@function
drive_adapter:
    push rbp
    push r15
    push r14
    push r13
    push r12
    push rsi
    push rdi
    push rbx
    sub rsp,0x218
    lea rbp,[rsp+0x80]
    mov r14,rsi
    jmp rdi
.size drive_adapter,.-drive_adapter

.global drive_menu_page
.type drive_menu_page,@function
drive_menu_page:
    mov rax,rdi
    mov rcx,rsi
    sub rsp,0x28
    call rax
    add rsp,0x28
    ret
.size drive_menu_page,.-drive_menu_page

.global drive_selection
.type drive_selection,@function
drive_selection:
    mov rax,rsi
    sub rsp,0x28
    call rdi
    add rsp,0x28
    ret
.size drive_selection,.-drive_selection

.global drive_capture
.type drive_capture,@function
drive_capture:
    push rbp
    mov rbp,rsi
    sub rsp,0x20
    call rdi
    add rsp,0x20
    pop rbp
    ret
.size drive_capture,.-drive_capture

.global drive_capture_abi
.type drive_capture_abi,@function
drive_capture_abi:
    push rbp
    push r12
    push r13
    push rbx
    sub rsp,0x28
    mov rbp,rsi
    mov r12,rdx
    mov r13,rdi
    mov rcx,0x1111222233334444
    mov rdx,0x2222333344445555
    mov r8,0x3333444455556666
    mov r9,0x4444555566667777
    call r13
    mov QWORD PTR [r12],rax
    mov QWORD PTR [r12+8],rdi
    mov QWORD PTR [r12+16],rcx
    mov QWORD PTR [r12+24],rdx
    mov QWORD PTR [r12+32],r8
    mov QWORD PTR [r12+40],r9
    add rsp,0x28
    pop rbx
    pop r13
    pop r12
    pop rbp
    ret
.size drive_capture_abi,.-drive_capture_abi

.global drive_map_label
.type drive_map_label,@function
drive_map_label:
    push rbp
    push r15
    push r14
    push r13
    push r12
    push rsi
    push rdi
    push rbx
    sub rsp,0x28
    mov rbp,rsi
    mov r14,rdi
    mov r13,rcx
    mov r8,rdx
    mov r11d,23
    mov r12,0xAAAAAAAAAAAAAAAA
    mov rsi,0x32762d70616d2d6e
    call r14
    mov QWORD PTR [r13],r12
    mov QWORD PTR [r13+8],r11
    add rsp,0x28
    pop rbx
    pop rdi
    pop rsi
    pop r12
    pop r13
    pop r14
    pop r15
    pop rbp
    ret
.size drive_map_label,.-drive_map_label

.global drive_cli_check
.type drive_cli_check,@function
drive_cli_check:
    push rbx
    mov rbx,rsi
    sub rsp,0x20
    call rdi
    add rsp,0x20
    pop rbx
    ret
.size drive_cli_check,.-drive_cli_check

.global drive_world_path
.type drive_world_path,@function
drive_world_path:
    push rbp
    push r15
    push r14
    push r13
    push r12
    push rsi
    push rdi
    push rbx
    sub rsp,0x28
    mov rbp,rsi
    mov r12,rdx
    mov r15,rcx
    call rdi
    mov QWORD PTR [r15],r12
    add rsp,0x28
    pop rbx
    pop rdi
    pop rsi
    pop r12
    pop r13
    pop r14
    pop r15
    pop rbp
    ret
.size drive_world_path,.-drive_world_path
.section .note.GNU-stack,"",@progbits
