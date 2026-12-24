; screen.s - V9938 TEXT 2 screen: 26 rows of 80 cells.
;
; The terminal draws into RAM rows (ROWS) reached through rowptr, so a
; scroll moves pointers, not text. screen_flush copies the rows marked dirty
; to VRAM: 80 names and 10 highlight bytes each, by OTIR. Highlight uses the
; TEXT 2 blink table with R#13 = F0h, which shows the blink colours (text
; and background swapped) all the time. The V9938 has no vertical scroll in
; text modes, and VRAM writes closer than about 20 T-states are lost, so
; everything goes through these block copies.
;
; Rows 0-24 are the terminal, row 25 the status bar (STATROW), and the half
; row 26 that a 212-line screen shows is kept blank.

; screen_init: TEXT 2 with PICOTERM's font, all rows blank.
screen_init:
    call font_build
    di
    ld hl,vdp_init
.reg:
    ld a,(hl)
    cp #FF
    jr z,.regs
    inc hl
    out (VDP_CTRL),a
    ld a,(hl)
    inc hl
    out (VDP_CTRL),a
    jr .reg
.regs:
    ld a,(RG8SAV)
    out (VDP_CTRL),a
    ld a,8+#80
    out (VDP_CTRL),a
    ld a,(RG9SAV)
    or #80                      ; LN: 212 lines, 26.5 rows
    out (VDP_CTRL),a
    ld a,9+#80
    out (VDP_CTRL),a
    ei
    call apply_colours
    ld de,V_PAT                 ; font
    call vram_waddr
    ld hl,FONTBUF
    ld bc,VDP_DATA              ; B = 0: 256 bytes per OTIR
    ld e,8
.font:
    otir
    dec e
    jr nz,.font
    ld de,V_NAME                ; 27 rows of spaces
    ld bc,27*80
    ld l,' '
    call vram_fill
    ld de,V_BLINK               ; no highlight
    ld bc,27*10
    ld l,0
    call vram_fill
    ld hl,ROWS                  ; rows in order, status bar last
    ld de,rowptr
    ld b,25
.ptr:
    ex de,hl
    ld (hl),e
    inc hl
    ld (hl),d
    inc hl
    ex de,hl
    ld a,l
    add a,128
    ld l,a
    jr nc,.pnext
    inc h
.pnext:
    djnz .ptr
    ex de,hl
    ld (hl),lo(STATROW)
    inc hl
    ld (hl),hi(STATROW)
    xor a
    ld (c_drawn),a
    ld (t_fill),a
    ld a,1
    ld (screen_on),a
    call cls_all
    jp status_clear

; Registers for TEXT 2; R#8 and R#9 come from the BIOS copies.
vdp_init:
    defb #04,#80+0              ; M4: with M1, TEXT 2
    defb #70,#80+1              ; display on, frame interrupt, M1
    defb #03,#80+2              ; names at #0000 (low bits must be 1)
    defb #2F,#80+3              ; blink table at #0A00 (low bits 1)
    defb #00,#80+10
    defb #02,#80+4              ; patterns at #1000
    defb #F0,#80+13             ; blink colours shown all the time
    defb #00,#80+14             ; VRAM bank 0
    defb #00,#80+23             ; no display offset
    defb #FF

; apply_colours: R#7 = text on background, R#12 = the same swapped.
apply_colours:
    ld a,(cfg_pen)
    add a,a
    add a,a
    add a,a
    add a,a
    ld b,a
    ld a,(cfg_paper)
    or b
    ld c,7
    call vdp_reg
    rrca
    rrca
    rrca
    rrca
    ld c,12
    jp vdp_reg

; vdp_reg: A -> register C. Keeps A, BC, DE, HL.
vdp_reg:
    push af
    di
    out (VDP_CTRL),a
    ld a,c
    or #80
    out (VDP_CTRL),a
    ei
    pop af
    ret

; vram_waddr: VRAM write address DE (below #4000). Keeps BC, DE, HL.
vram_waddr:
    ld a,e
    di
    out (VDP_CTRL),a
    ld a,d
    and #3F
    or #40
    out (VDP_CTRL),a
    ei
    ret

; vram_fill: BC bytes of L from VRAM address DE (47 T-states a byte).
vram_fill:
    call vram_waddr
.lp:
    ld a,l
    out (VDP_DATA),a
    dec bc
    ld a,b
    or c
    jr nz,.lp
    ret

; font_build: FONTBUF = blank controls, the main ROM's ASCII (backslash
; replaced: Japanese ROMs have a yen sign there), PICOTERM's CP437 128-255.
font_build:
    ld hl,FONTBUF
    ld de,FONTBUF+1
    ld bc,2047
    ld (hl),0
    ldir
    ld hl,CGTABL
    call rom_byte
    ld e,a
    inc hl
    call rom_byte
    ld d,a
    ld hl,32*8
    add hl,de                   ; HL = ROM glyph 32
    ld de,FONTBUF+32*8
    ld bc,95*8
.rom:
    call rom_byte
    ld (de),a
    inc hl
    inc de
    dec bc
    ld a,b
    or c
    jr nz,.rom
    ld hl,font_bslash
    ld de,FONTBUF+#5C*8
    ld bc,8
    ldir
    ld hl,font_ext
    ld de,FONTBUF+#400
    ld bc,1024
    ldir
    ret

; screen_restore: SCREEN 0 as the BIOS sets it (font, colours, width).
screen_restore:
    ld a,(screen_on)
    or a
    ret z
    xor a
    ld (screen_on),a
    ld c,13                     ; blink off: no highlight survives
    call vdp_reg
    ld de,#0800                 ; the BIOS blink table (80 columns) and ours
    ld bc,#0B10-#0800
    ld l,a
    call vram_fill
    ld ix,INITXT
    jp bios_call

; ---------------------------------------------------------------------------
; RAM rows.

; row_base: A = row 0-25 -> HL = its buffer. Keeps BC, DE.
row_base:
    add a,a
    ld l,a
    ld h,hi(rowptr)
    ld a,(hl)
    inc l
    ld h,(hl)
    ld l,a
    ret

; mark_dirty: A = row. Keeps AF, BC, DE, HL.
mark_dirty:
    push hl
    ld l,a
    set 7,l
    ld h,hi(dirty)
    ld (hl),1
    pop hl
    ret

; dirty_range: rows D to E. Keeps BC, DE. Once a range has covered rows
; 0-24, later ones return at once until the next flush: a scrolling flood
; marks the screen a single time per pass.
dirty_range:
    ld a,(all_dirty)
    or a
    ret nz
    ld a,d
    or lo(dirty)
    ld l,a
    ld h,hi(dirty)
    ld a,e
    sub d
    inc a
    cp 25
    jr nz,.lp
    ld (all_dirty),a
.lp:
    ld (hl),1
    inc l
    dec a
    jr nz,.lp
    ret

; fill_row: A = row: spaces with the erase highlight (t_fill). By PUSH,
; downwards from the flag: about 5 T-states a byte.
fill_row:
    call mark_dirty
    call row_base
    ld a,l
    add a,ROW_FLAG
    ld l,a
    ld a,(t_fill)
    ld (hl),a                   ; the flag
    ld d,a
    ld e,a
    ld (fill_sp),sp
    di
    ld sp,hl
    repeat 5                    ; 10 highlight bytes
    push de
    rend
    ld de,#2020
    repeat 40                   ; 80 spaces
    push de
    rend
    ld sp,(fill_sp)
    ei
    ret

; fill_span: A = row, C = first column, B = count (1-80): erase.
fill_span:
    call mark_dirty
    call row_base
    push hl
    push bc
    ld a,l
    add a,c
    ld l,a
    ld a,' '
.lp:
    ld (hl),a
    inc l
    djnz .lp
    pop bc
    pop hl
    ld a,(t_fill)
; attr_range: HL = row buffer, C = first column, B = count (1-80),
; A = 0 (clear) or #FF (highlight). Keeps DE.
attr_range:
    push de
    ld e,a
    ld a,l
    add a,ROW_FLAG
    ld d,a                      ; D = low byte of the flag
    ld a,e
    or a
    jr nz,.set
    push hl
    ld l,d
    ld a,(hl)
    pop hl
    or a
    jr z,.done                  ; nothing highlighted in this row
    jr .go
.set:
    push hl
    ld l,d
    ld (hl),1
    pop hl
.go:
    ld a,c
    rrca
    rrca
    rrca
    and 15
    add a,ROW_ATTR
    add a,l
    ld l,a                      ; HL = first highlight byte
    ld a,c
    and 7
    ld d,#80
    jr z,.mask
.ms:
    srl d
    dec a
    jr nz,.ms
.mask:                          ; D = first cell's bit
    ld a,e
    or a
    jr z,.clr
.slp:
    ld a,d
    cp #80
    jr nz,.s1
    ld a,b
    cp 8
    jr c,.s1
    ld (hl),#FF                 ; eight cells at once
    inc l
    sub 8
    ld b,a
    jr z,.done
    jr .slp
.s1:
    ld a,(hl)
    or d
    ld (hl),a
    rrc d
    jr nc,.s2
    inc l
.s2:
    djnz .slp
    jr .done
.clr:
    ld a,d
    cp #80
    jr nz,.c1
    ld a,b
    cp 8
    jr c,.c1
    ld (hl),0
    inc l
    sub 8
    ld b,a
    jr z,.done
    jr .clr
.c1:
    ld a,d
    cpl
    and (hl)
    ld (hl),a
    rrc d
    jr nc,.c2
    inc l
.c2:
    djnz .clr
.done:
    pop de
    ret

; cls_all: erase rows 0-24.
cls_all:
    xor a
.lp:
    push af
    call fill_row
    pop af
    inc a
    cp 25
    jr nz,.lp
    ret

; scroll_up1: D = top row, E = bottom row. Rows move up one inside the
; region and the bottom row is erased.
scroll_up1:
    call dirty_range
    ld a,e
    sub d
    jr z,.erase
    add a,a
    ld c,a
    ld b,0                      ; BC = bytes of pointers that move
    ld a,d
    add a,a
    ld l,a
    ld h,hi(rowptr)             ; HL = &rowptr[top]
    push de
    ld e,(hl)
    inc l
    ld d,(hl)
    dec l
    push de                     ; old top buffer
    ld d,h
    ld e,l
    inc l
    inc l
    ldir                        ; DE ends at &rowptr[bottom]
    ex de,hl
    pop de
    ld (hl),e
    inc l
    ld (hl),d
    pop de
.erase:
    ld a,e
    jp fill_row

; scroll_down1: D = top row, E = bottom row. Rows move down one and the
; top row is erased.
scroll_down1:
    call dirty_range
    ld a,e
    sub d
    jr z,.erase
    add a,a
    ld c,a
    ld b,0
    ld a,e
    add a,a
    inc a
    ld l,a
    ld h,hi(rowptr)             ; HL = high byte of rowptr[bottom]
    push de
    ld d,(hl)
    dec l
    ld e,(hl)
    inc l
    push de                     ; old bottom buffer
    ld d,h
    ld e,l
    dec l
    dec l
    lddr                        ; DE ends at the high byte of rowptr[top]
    ex de,hl
    pop de
    ld (hl),d
    dec l
    ld (hl),e
    pop de
.erase:
    ld a,d
    jp fill_row

; shift_cells: insert (sh_dir 1) or delete (0) sh_n cells at t_col in the
; 80-byte array at HL; vacated cells get C.
shift_cells:
    push hl
    ld a,(t_col)
    ld e,a
    ld a,(sh_n)
    ld b,a
    add a,e
    ld d,a                      ; D = col + n
    ld a,80
    sub d                       ; cells that move
    ld (sh_move),a
    ld a,(sh_dir)
    or a
    jr z,.delete
    ld a,(sh_move)
    or a
    jr z,.ifill
    push bc
    push hl
    ld c,a
    ld b,0
    ld a,l
    add a,79
    ld l,a
    ld e,l
    ld d,h                      ; DE = last cell
    ld a,(sh_n)
    neg
    add a,l
    ld l,a                      ; HL = last cell that moves
    lddr
    pop hl
    pop bc
.ifill:
    ld a,(t_col)
    jr .fill
.delete:
    ld a,(sh_move)
    or a
    jr z,.dfill
    push bc
    push hl
    ld c,a
    ld b,0
    ld a,(t_col)
    add a,l
    ld e,a
    ld a,l
    add a,d
    ld l,a                      ; HL = col + n
    ld d,h                      ; DE = col
    ldir
    pop hl
    pop bc
.dfill:
    ld a,80
    sub b
.fill:                          ; A = first column, B = count
    add a,l
    ld l,a
    pop af                      ; (the saved HL; C is the fill value)
.fl:
    ld (hl),c
    inc l
    djnz .fl
    ret

; row_shift: ICH/DCH on the cursor row; sh_dir and sh_n are set.
row_shift:
    ld a,(t_row)
    call mark_dirty
    call row_base
    push hl
    ld c,' '
    call shift_cells
    pop hl
    push hl
    ld de,TMPROW                ; unpack the highlight bits, one per cell
    ld a,l
    add a,ROW_ATTR
    ld l,a
    ld b,10
.un:
    ld c,(hl)
    inc l
    push bc
    ld b,8
.ub:
    xor a
    rl c
    sbc a,a
    ld (de),a
    inc de
    djnz .ub
    pop bc
    djnz .un
    ld hl,TMPROW
    ld a,(t_fill)
    ld c,a
    call shift_cells
    pop hl
    ld a,l                      ; pack them back
    add a,ROW_ATTR
    ld l,a
    ld de,TMPROW
    ld b,10
.pk:
    push bc
    ld b,8
.pb:
    ld a,(de)
    inc de
    rla
    rl c
    djnz .pb
    ld (hl),c
    inc l
    pop bc
    djnz .pk
    ld (hl),1                   ; flag: may hold highlight
    ret

; ---------------------------------------------------------------------------
; VRAM.

; screen_flush: copy dirty rows to VRAM.
screen_flush:
    di
    xor a
    out (VDP_CTRL),a
    ld a,14+#80
    out (VDP_CTRL),a
    ei
    xor a
    ld (all_dirty),a
    ld hl,dirty
    ld b,26
.lp:
    ld a,(hl)
    or a
    jr nz,.row
.next:
    inc l
    djnz .lp
    ret
.row:
    ld (hl),0
    push hl
    push bc
    ld a,26
    sub b                       ; row number
    add a,a
    ld c,a
    ld b,0
    ld hl,row_vname
    add hl,bc
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld hl,row_vblink
    add hl,bc
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ld (fl_blink),hl
    ld a,c
    rrca
    call row_base
    call vram_waddr
    ld bc,80*256+VDP_DATA
    otir
    ld de,(fl_blink)
    call vram_waddr
    ld b,10
    otir
    pop bc
    pop hl
    jr .next

row_vname:
    repeat 26,r
    defw V_NAME+(r-1)*80
    rend
row_vblink:
    repeat 26,r
    defw V_BLINK+(r-1)*10
    rend

; cursor_on: show the cursor at (t_row, t_col) by inverting its highlight
; bit in VRAM only. The rows must be flushed.
cursor_on:
    ld a,(c_drawn)
    or a
    ret nz
    ld a,(t_curs)
    or a
    ret z
    ld a,(t_row)
    ld c,a
    ld a,(t_col)
    ld b,a
; cursor_at: C = row, B = column.
cursor_at:
    ld a,c
    ld (c_row),a
    ld a,1
    ld (c_drawn),a
    ld a,b
    rrca
    rrca
    rrca
    and 15
    ld e,a                      ; byte in the row
    ld a,c
    call row_base
    ld a,l
    add a,ROW_ATTR
    add a,e
    ld l,a
    ld a,b
    and 7
    ld d,#80
    jr z,.m
.ms:
    srl d
    dec a
    jr nz,.ms
.m:
    ld a,(hl)
    xor d
    push af
    ld a,c                      ; VRAM: V_BLINK + row * 10 + byte
    add a,a
    ld l,a
    ld h,0
    ld bc,row_vblink
    add hl,bc
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ld d,0
    add hl,de
    ex de,hl
    call vram_waddr
    pop af
    out (VDP_DATA),a
    ret

; cursor_off: the next flush rewrites the cursor's row without it.
cursor_off:
    ld a,(c_drawn)
    or a
    ret z
    xor a
    ld (c_drawn),a
    ld a,(c_row)
    jp mark_dirty

; ---------------------------------------------------------------------------
; Status bar (row 25), always highlighted.

; status_clear: blank bar.
status_clear:
    ld hl,STATROW
    ld b,80
.c:
    ld (hl),' '
    inc l
    djnz .c
    ld b,11
.a:
    ld (hl),#FF
    inc l
    djnz .a
    ld a,25
    jp mark_dirty

; status_text: HL = ui_text string drawn on the bar from column 0; the
; rest of the bar is blanked.
status_text:
    push hl
    call status_clear
    pop hl
    ld a,25
    ld (ui_row),a
    xor a
    ld (ui_col),a
    jp ui_text
