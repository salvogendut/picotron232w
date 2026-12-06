; screen.s - Mode 2 display engine.
;
; Text cell (row, col), scanline k, lives at
;     &C000 + k*&800 + ((scr_offset + row*80 + col) AND &7FF)
; scr_offset moves by 80 bytes per hardware scroll. Within one scanline
; block a text row can wrap from &xFFF back to &x000; at most one of the
; 25 visible rows wraps at a time and the slow paths below handle it.
;
; Glyph planes: FONT+p*256+code holds scanline GRAY(p) of each glyph, with
; GRAY = 0,1,3,2,6,7,5,4. Walking the planes in order flips a single bit
; of H per scanline (SET/RES 3,4,5), so the blitter never reloads H.

; ---------------------------------------------------------------------------
; cell_addr: A = row (0-25), C = column (0-79) -> HL = scanline-0 address.
; Preserves BC, DE.
cell_addr:
    push de
    add a,a
    ld l,a
    ld h,hi(ROW80)
    ld e,(hl)
    inc l
    ld d,(hl)
    ld hl,(scr_offset)
    add hl,de
    ld e,c
    ld d,0
    add hl,de
    ld a,h
    and 7
    or #C0
    ld h,a
    pop de
    ret

; cur_addr: HL = address of the cursor cell. Preserves BC, DE.
cur_addr:
    push bc
    ld a,(t_col)
    ld c,a
    ld a,(t_row)
    call cell_addr
    pop bc
    ret

; row_wraps: HL = scanline-0 address of a row start. Carry set when the
; row's 80 bytes cross the 2K wrap. Preserves everything but AF.
row_wraps:
    ld a,h
    and 7
    cp 7
    jr nz,.no
    ld a,#B0
    cp l
    ret
.no:
    and a
    ret

; seg_len: HL = screen address of a row start on any scanline.
; A = bytes before the end of its 2K block, capped at 80. Preserves others.
seg_len:
    ld a,h
    and 7
    cp 7
    ld a,80
    ret nz
    ld a,l
    neg
    jr z,.full
    cp 80
    ret c
.full:
    ld a,80
    ret

; ---------------------------------------------------------------------------
; draw_glyph: A = character, HL = cell address (scanline 0),
; E = mode (bit 0 inverse, bit 1 underline). Preserves HL, E.
draw_glyph:
    ld c,a
    ld b,hi(FONT)
    ld a,e
    rra
    sbc a,a
    ld d,a                      ; D = XOR mask
    ld a,(bc)
    xor d
    ld (hl),a
    inc b
    set 3,h                     ; scanline 1
    ld a,(bc)
    xor d
    ld (hl),a
    inc b
    set 4,h                     ; 3
    ld a,(bc)
    xor d
    ld (hl),a
    inc b
    res 3,h                     ; 2
    ld a,(bc)
    xor d
    ld (hl),a
    inc b
    set 5,h                     ; 6
    ld a,(bc)
    xor d
    ld (hl),a
    inc b
    set 3,h                     ; 7: underline row
    ld a,(bc)
    bit 1,e
    jr z,.nul
    ld a,#FF
.nul:
    xor d
    ld (hl),a
    inc b
    res 4,h                     ; 5
    ld a,(bc)
    xor d
    ld (hl),a
    inc b
    res 3,h                     ; 4
    ld a,(bc)
    xor d
    ld (hl),a
    res 5,h                     ; back to scanline 0
    ret

; ---------------------------------------------------------------------------
; Text cursor: an XOR block, drawn only while the terminal is idle.

cursor_on:
    ld a,(c_drawn)
    or a
    ret nz
    ld a,(t_curs)
    or a
    ret z
    call cur_addr
    ld (c_addr),hl
    ld a,1
    ld (c_drawn),a
    jr cursor_xor
cursor_off:
    ld a,(c_drawn)
    or a
    ret z
    xor a
    ld (c_drawn),a
    ld hl,(c_addr)
cursor_xor:
    ld b,8
.lp:
    ld a,(hl)
    cpl
    ld (hl),a
    ld a,h
    add a,8
    ld h,a
    djnz .lp
    ret

; ---------------------------------------------------------------------------
; CRTC start address from scr_offset (bytes): R12 = &30 | off>>9,
; R13 = (off>>1) AND &FF.
crtc_offset:
    ld hl,(scr_offset)
    srl h
    rr l
    ld a,h
    or #30
    ld bc,#BC0C
    out (c),c
    inc b
    out (c),a
    dec b
    inc c
    out (c),c
    inc b
    out (c),l
    ret

; Whole-screen hardware scrolls. The _nc forms leave the uncovered row
; uncleared for callers that restore fixed rows first.
hw_up:
    call hw_up_nc
    ld a,24
    jp fill_row
hw_up_nc:
    ld hl,(scr_offset)
    ld de,80
    add hl,de
    jr hw_set
hw_down:
    call hw_down_nc
    xor a
    jp fill_row
hw_down_nc:
    ld hl,(scr_offset)
    ld de,-80
    add hl,de
hw_set:
    ld a,h
    and 7
    ld h,a
    ld (scr_offset),hl
    jp crtc_offset

; ---------------------------------------------------------------------------
; scroll_up1: D = top row, E = bottom row. Rows D+1..E move up one, row E
; is cleared. With top 0 and few fixed rows below the region the hardware
; scrolls and the fixed rows are copied back; otherwise rows are copied.
scroll_up1:
    ld a,d
    or a
    jr nz,.soft
    ld a,e
    cp 24
    jp z,hw_up
    cp 13
    jr c,.soft
    push de
    call hw_up_nc
    pop de
    ld a,24
.fix:
    cp e
    jr z,.clear
    ld c,a
    dec a
    ld b,a
    push af
    push de
    call copy_row
    pop de
    pop af
    jr .fix
.soft:
    ld a,d
.sl:
    cp e
    jr z,.clear
    ld c,a
    inc a
    ld b,a
    push af
    push de
    call copy_row
    pop de
    pop af
    jr .sl
.clear:
    ld a,e
    jp fill_row

; scroll_down1: D = top row, E = bottom row. Rows D..E-1 move down one,
; row D is cleared.
scroll_down1:
    ld a,d
    or a
    jr nz,.soft
    ld a,e
    cp 24
    jp z,hw_down
    cp 13
    jr c,.soft
    push de
    call hw_down_nc
    pop de
    ld a,e                      ; rows E+1..24 come back from one below
.fix:
    inc a
    cp 25
    jr z,.clear
    ld c,a
    inc a
    ld b,a                      ; row 25 is the off-screen old row 24
    dec a
    push af
    push de
    call copy_row
    pop de
    pop af
    jr .fix
.soft:
    ld a,e
.sl:
    cp d
    jr z,.clear
    ld c,a
    dec a
    ld b,a
    push af
    push de
    call copy_row
    pop de
    pop af
    jr .sl
.clear:
    ld a,d
    jp fill_row

; copy_row: B = source row, C = destination row (0-25).
copy_row:
    ld a,c
    push bc
    ld c,0
    call cell_addr
    ex de,hl                    ; DE = destination
    pop bc
    ld a,b
    ld c,0
    call cell_addr              ; HL = source
    call row_wraps
    jr c,.slow
    ex de,hl
    call row_wraps
    ex de,hl
    jr c,.slow
    ld b,8
.fast:
    push bc
    push hl
    push de
    call ldi80
    pop de
    pop hl
    pop bc
    ld a,h
    add a,8
    ld h,a
    ld a,d
    add a,8
    ld d,a
    djnz .fast
    ret
.slow:
    ld b,8
.sl:
    push bc
    push hl
    push de
    call scan_to_tmp
    pop hl
    push hl
    call tmp_to_scan
    pop de
    pop hl
    pop bc
    ld a,h
    add a,8
    ld h,a
    ld a,d
    add a,8
    ld d,a
    djnz .sl
    ret

ldi80:
    repeat 80
    ldi
    rend
    ret

; scan_to_tmp: copy the 80 bytes of a row on one scanline (HL) to TMPROW.
scan_to_tmp:
    call seg_len
    ld de,TMPROW
    ld c,a
    ld b,0
    push bc
    ldir
    pop bc
    ld a,80
    sub c
    ret z
    ld c,a
    ld a,h
    sub 8
    ld h,a
    ldir
    ret

; tmp_to_scan: copy TMPROW back to a row on one scanline (HL).
tmp_to_scan:
    call seg_len
    ex de,hl
    ld hl,TMPROW
    ld c,a
    ld b,0
    push bc
    ldir
    pop bc
    ld a,80
    sub c
    ret z
    ld c,a
    ld a,d
    sub 8
    ld d,a
    ldir
    ret

; ---------------------------------------------------------------------------
; fill_row: A = row, cleared to t_fill on all scanlines.
fill_row:
    ld c,0
    call cell_addr
    call row_wraps
    ld a,(t_fill)
    jr c,.slow
    ld d,a
    ld e,a
    ld bc,80
    add hl,bc
    ld (save_sp),sp
    ld b,8
    di
.lp:
    ld sp,hl
    repeat 40
    push de
    rend
    ld a,h
    add a,8
    ld h,a
    djnz .lp
    ld sp,(save_sp)
    ei
    ret
.slow:
    ld c,a
    ld b,80
    jp fill_span

; fill_span: HL = scanline-0 address, B = count (1-80, within one row),
; C = fill byte. Fills all eight scanlines, splitting at the 2K wrap.
fill_span:
    call seg_len
    cp b
    jr c,.split
    jp fill_seg8
.split:
    ld d,a
    ld a,b
    sub d
    ld e,a                      ; E = bytes after the wrap
    ld b,d
    push hl
    push de
    call fill_seg8
    pop de
    pop hl
    ld hl,#C000
    ld b,e
    jp fill_seg8

; fill_seg8: HL = start, B = count (1-80, no wrap), C = fill byte.
; Preserves C.
fill_seg8:
    ld a,b
    add a,a
    ld e,a
    ld d,0
    push hl
    ld hl,fill80_end
    or a
    sbc hl,de
    ld (.go+1),hl
    pop hl
    ld b,8
.lp:
    push hl
    ld a,c
.go:
    call fill80_end
    pop hl
    ld a,h
    add a,8
    ld h,a
    djnz .lp
    ret

fill80:
    repeat 80
    ld (hl),a
    inc hl
    rend
fill80_end:
    ret

; cls_all: fill the whole 16K screen with A, 128 bytes per interrupt-off
; burst.
cls_all:
    ld d,a
    ld e,a
    ld (save_sp),sp
    ld hl,0
    ld b,128
.lp:
    di
    ld sp,hl
    repeat 64
    push de
    rend
    ld hl,0
    add hl,sp
    ld sp,(save_sp)
    ei
    djnz .lp
    ret

; ---------------------------------------------------------------------------
; Row save/restore for the in-session menu bar (row 24 <-> SAVEROW).
save_row24:
    ld de,SAVEROW
    jr row24_xfer
restore_row24:
    ld de,SAVEROW+1             ; odd marks the restore direction
row24_xfer:
    push de
    ld a,24
    ld c,0
    call cell_addr
    pop de
    ld b,8
.lp:
    push bc
    push hl
    push de
    bit 0,e
    jr nz,.put
    call scan_to_tmp
    pop de
    push de
    ld hl,TMPROW
    ld bc,80
    ldir
    jr .next
.put:
    ex de,hl
    dec hl
    ld de,TMPROW
    ld bc,80
    ldir
    pop de
    pop hl
    push hl
    push de
    call tmp_to_scan
.next:
    pop de
    ld hl,80
    add hl,de
    ex de,hl
    pop hl
    pop bc
    ld a,h
    add a,8
    ld h,a
    djnz .lp
    ret
