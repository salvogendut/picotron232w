; screen.s - VDC 8563 80-column text: 24 terminal rows and a status bar.
;
; The terminal draws into RAM rows (one 256-byte page each: 80 characters,
; then their 80 VDC attribute bytes at +128) reached through rowptr, as the
; MSX PICOTERM does. Each row keeps a dirty span (dmin..dmax); screen_flush
; copies only those cells to the VDC. Every VDC access waits for the chip's
; ready bit, so the copies are slow (about 65 T-states a byte); the VDC's
; own block copy and block fill do the heavy work instead: a scroll is a
; block copy inside VDC RAM and an erased row a block fill. When one pass
; would scroll more than SCROLL_HW_MAX times, the rest are done in RAM and
; the whole region is copied once at the flush.
;
; The VDC holds two character sets; CP/M shows the second (attribute bit
; 7), which its BIOS fills with the Commodore glyphs in ASCII order, so
; PICOTERM writes ASCII straight into VDC RAM and replaces only glyphs
; 128-255 of that set with CP437. CP/M's screen, attributes, cursor and
; those glyphs are saved at start and put back at exit, so CP/M carries
; on as if PICOTERM had not run.

SCROLL_HW_MAX equ 16

A_ALT   equ #80                 ; VDC attribute bits: second character set
A_REV   equ #40                 ; reverse
A_UL    equ #20                 ; underline
A_BLINK equ #10                 ; blink

; ---------------------------------------------------------------------------
; VDC access. BC = VDC_REG is the port pair throughout.

; vdc_put: A -> register E. Keeps DE, HL.
vdc_put:
    push af
    ld bc,VDC_REG
    out (c),e
.w:
    in a,(c)
    jp p,.w
    pop af
    inc c
    out (c),a
    dec c
    ret

; vdc_get: A = register -> A = its value. Keeps DE, HL.
vdc_get:
    ld bc,VDC_REG
    out (c),a
.w:
    in a,(c)
    jp p,.w
    inc c
    in a,(c)
    dec c
    ret

; vdc_get_timed: as vdc_get, carry set; carry clear when nothing answers.
vdc_get_timed:
    ld bc,VDC_REG
    out (c),a
    ld hl,0
.w:
    in a,(c)
    jp m,.ok
    dec hl
    ld a,h
    or l
    jr nz,.w
    ret
.ok:
    inc c
    in a,(c)
    dec c
    scf
    ret

; vdc_addr: update address HL, then register 31 selected for data.
; Keeps DE, HL.
vdc_addr:
    ld a,h
    ld e,18
    call vdc_put
    ld a,l
    inc e
    call vdc_put
    ld a,31
    out (c),a
    ret

; vdc_write: D bytes (1-256) from (HL) to register 31. Keeps E.
vdc_write:
    ld bc,VDC_REG
.lp:
    in a,(c)
    jp p,.lp
    inc c
    ld a,(hl)
    out (c),a
    dec c
    inc hl
    dec d
    jr nz,.lp
    ret

; vdc_read: DE bytes (1-65535) from register 31 into (HL).
vdc_read:
    ld bc,VDC_REG
.lp:
    in a,(c)
    jp p,.lp
    inc c
    in a,(c)
    dec c
    ld (hl),a
    inc hl
    dec de
    ld a,d
    or e
    jr nz,.lp
    ret

; vdc_fill: DE bytes (1-65535) of A from VDC address HL: the first through
; register 31, the rest by block write (register 30).
vdc_fill:
    push de
    push af
    call vdc_addr
    pop af
    ld bc,VDC_REG
.w:
    in e,(c)
    jp p,.w
    inc c
    out (c),a
    pop hl
    dec hl                      ; HL = bytes left
; vdc_blocks: HL bytes more through register 30, 256 at a time.
vdc_blocks:
.chunk:
    ld a,h
    or l
    ret z
    ld a,h
    or a
    jr nz,.full
    ld a,l
    ld hl,0
    jr .go
.full:
    dec h
    xor a                       ; 0 = 256
.go:
    ld e,30
    call vdc_put
    call rx_poll                ; let the line in while the VDC works,
    call key_latch              ; and notice keys
    jr .chunk

; vdc_copy: (cp_len) bytes from VDC (cp_src) to (cp_dst), upwards.
vdc_copy:
    ld a,(v_r24)
    or #80                      ; block copy
    ld e,24
    call vdc_put
    ld hl,(cp_dst)
    ld a,h
    ld e,18
    call vdc_put
    ld a,l
    inc e
    call vdc_put
    ld hl,(cp_src)
    ld a,h
    ld e,32
    call vdc_put
    ld a,l
    inc e
    call vdc_put
    ld hl,(cp_len)
    call vdc_blocks
    ld a,(v_r24)                ; block write again
    ld e,24
    jp vdc_put

; ---------------------------------------------------------------------------
; Start and end.

; screen_init: note CP/M's VDC set-up, save its screen and glyphs, load
; PICOTERM's glyphs 128-255 and its colours, all rows blank.
screen_init:
    ld a,12
    call vdc_get
    ld h,a
    ld a,13
    call vdc_get
    ld l,a
    ld (v_text),hl
    ld a,20
    call vdc_get
    ld h,a
    ld a,21
    call vdc_get
    ld l,a
    ld (v_attr),hl
    ld a,28
    call vdc_get
    and #E0
    ld h,a
    ld l,0
    ld (v_chars),hl
    ld a,10
    call vdc_get
    and #7F
    ld (v_r10),a
    ld a,11
    call vdc_get
    and #1F
    ld (v_r11),a
    ld a,14
    call vdc_get
    ld (v_r14),a
    ld a,15
    call vdc_get
    ld (v_r15),a
    ld a,24
    call vdc_get
    and #7F
    ld (v_r24),a
    ld a,26
    call vdc_get
    ld (v_r26),a
    ld hl,(v_text)              ; CP/M's screen
    call vdc_addr
    ld hl,SCRSAVE
    ld de,2000
    call vdc_read
    ld hl,(v_attr)
    call vdc_addr
    ld hl,SCRSAVE+2000
    ld de,2000
    call vdc_read
    ld hl,(v_chars)             ; glyphs 128-255 of the second set
    ld de,#1000+128*16
    add hl,de
    ld (v_font),hl
    push hl
    call vdc_addr
    ld hl,FONTSAVE
    ld de,128*16
    call vdc_read
    pop hl                      ; ours: CP437, 8 rows and 8 blank
    call vdc_addr
    ld hl,font_ext
    ld e,128
.glyph:
    call glyph8
    dec e
    jr nz,.glyph
    ld a,1
    ld (screen_on),a
    call apply_colours
    call cursor_hide
    ld hl,ROWS                  ; rows in order, status bar last
    ld b,25
    ld a,ROWPAGE
    ld de,rowptr
.ptr:
    ld (de),a
    inc de
    inc a
    djnz .ptr
    ld hl,dmin
    ld b,25
.clean:
    ld (hl),#FF
    set 6,l
    ld (hl),0
    res 6,l
    inc l
    djnz .clean
    xor a
    ld (all_dirty),a
    ld (sc_count),a
    ld a,(cfg_pen)
    or A_ALT
    ld (t_fill),a
    call cls_all
    jp status_clear

; glyph8: 8 rows from HL, then 8 blank ones. Keeps E.
glyph8:
    ld d,8
    call vdc_write
    push hl
    ld hl,zero8
    ld d,8
    call vdc_write
    pop hl
    ret

; screen_restore: CP/M's glyphs, screen and VDC registers back.
screen_restore:
    ld a,(screen_on)
    or a
    ret z
    xor a
    ld (screen_on),a
    ld hl,(v_font)
    call vdc_addr
    ld hl,FONTSAVE
    ld e,8
.font:
    ld d,0
    call vdc_write
    dec e
    jr nz,.font
    ld hl,(v_text)
    call vdc_addr
    ld hl,SCRSAVE
    call .screen
    ld hl,(v_attr)
    call vdc_addr
    ld hl,SCRSAVE+2000
    call .screen
    ld a,(v_r24)
    ld e,24
    call vdc_put
    ld a,(v_r26)
    ld e,26
    call vdc_put
    ld a,(v_r14)
    ld e,14
    call vdc_put
    ld a,(v_r15)
    ld e,15
    call vdc_put
    ld a,(v_r11)
    ld e,11
    call vdc_put
    ld a,(v_r10)
    ld e,10
    jp vdc_put
.screen:                        ; 2000 bytes from HL
    ld e,7
.blk:
    ld d,0
    call vdc_write
    dec e
    jr nz,.blk
    ld d,2000-7*256
    jp vdc_write

; apply_colours: the background colour (register 26, low nibble); the
; text colour goes into each cell's attribute.
apply_colours:
    ld a,(cfg_pen)
    add a,a
    add a,a
    add a,a
    add a,a
    ld b,a
    ld a,(cfg_paper)
    or b
    ld e,26
    jp vdc_put

; ---------------------------------------------------------------------------
; RAM rows.

; row_base: A = row 0-24 -> HL = its buffer. Keeps BC, DE.
row_base:
    ld l,a
    ld h,hi(rowptr)
    ld h,(hl)
    ld l,0
    ret

; row80: A = row -> HL = row * 80. Keeps BC, DE.
row80:
    add a,a
    ld l,a
    ld h,0
    push de
    ld de,row_off
    add hl,de
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    pop de
    ret

; mark_dirty: A = row, all of it. Keeps AF, BC, DE, HL.
mark_dirty:
    push hl
    ld l,a
    set 7,l
    ld h,hi(dmin)
    ld (hl),0
    ld h,hi(dmax)
    set 6,l                     ; dmax = dmin + 40h
    ld (hl),79
    res 6,l
    pop hl
    ret

; mark_span: A = row, C = first column, B = count (1-80). Keeps AF, BC,
; DE, HL.
mark_span:
    push hl
    push af
    ld l,a
    set 7,l
    ld h,hi(dmin)
    ld a,c
    cp (hl)
    jr nc,.max
    ld (hl),a
.max:
    set 6,l
    add a,b
    dec a                       ; last column
    cp (hl)
    jr c,.done
    ld (hl),a
.done:
    pop af
    pop hl
    ret

; dirty_range: rows D to E, all of them. Keeps BC, DE.
dirty_range:
    ld a,d
.lp:
    call mark_dirty
    cp e
    ret z
    inc a
    jr .lp

; fill_row: A = row: spaces in the erase attribute (t_fill), in RAM and,
; by block fill, on the VDC; the row is clean afterwards.
fill_row:
    push af
    call row_base
    ld a,(t_fill)
    ld d,a
    ld e,a
    ld (fill_sp),sp
    ld a,l
    add a,ROW_ATTR+80
    ld l,a
    ld sp,hl
    repeat 40                   ; 80 attributes, downwards
    push de
    rend
    ld l,80
    ld sp,hl
    ld de,#2020
    repeat 40                   ; 80 spaces
    push de
    rend
    ld sp,(fill_sp)
    ld l,ROW_MIX
    ld (hl),0                   ; one attribute across the row
    ld a,(all_dirty)
    or a
    jr z,.vdc
    pop af                      ; the screen is redrawn at the flush:
    jp mark_dirty               ; the row goes with the rest
.vdc:
    pop af
; vfill_row: A = row: blank on the VDC and marked clean.
vfill_row:
    push af
    ld l,a
    set 7,l
    ld h,hi(dmin)
    ld (hl),#FF
    set 6,l
    ld (hl),0
    call row80
    push hl
    ld de,(v_text)
    add hl,de
    ld de,80
    ld a,' '
    call vdc_fill
    pop hl
    ld de,(v_attr)
    add hl,de
    ld de,80
    ld a,(t_fill)
    call vdc_fill
    pop af
    ret

; fill_span: A = row, C = first column, B = count (1-80): erase.
fill_span:
    call mark_span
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
; attr_range: HL = row buffer, C = first column, B = count (1-80), A =
; attribute. Keeps DE. Keeps the row's ROW_MIX flag: 0 while all its
; attributes are the same, so that a flush can block-fill them.
attr_range:
    push hl
    push bc
    push af
    ld l,ROW_MIX
    ld a,(hl)
    or a
    jr nz,.mixed
    ld l,ROW_ATTR               ; one attribute across the row: this one?
    pop af
    push af
    cp (hl)
    jr z,.none                  ; yes: every cell has it already
    ld a,b
    cp 80
    jr z,.set                   ; all of the row: still one attribute
    ld l,ROW_MIX
    ld (hl),1
    jr .set
.mixed:
    ld a,b
    cp 80
    jr nz,.set
    ld l,ROW_MIX
    ld (hl),0                   ; all of the row: one attribute again
    jr .set
.none:
    pop af
    pop bc
    pop hl
    ret
.set:
    pop af
    pop bc
    pop hl
    push hl
    push bc
    ld b,a
    ld a,l
    add a,ROW_ATTR
    add a,c
    ld l,a
    ld a,b
    pop bc
    push bc
.lp:
    ld (hl),a
    inc l
    djnz .lp
    pop bc
    pop hl
    ret

; cls_all: erase rows 0-23.
cls_all:
    xor a
.lp:
    push af
    call fill_row
    pop af
    inc a
    cp TROWS
    jr nz,.lp
    ret

; scroll_up1: D = top row, E = bottom row. Rows move up one inside the
; region and the bottom row is erased.
scroll_up1:
    ld a,e
    sub d
    jr z,.erase
    ld a,(all_dirty)
    or a
    jr nz,.soft
    ld a,(sc_count)
    inc a
    ld (sc_count),a
    cp SCROLL_HW_MAX
    jr nc,.many
    push de                     ; the VDC shows exactly what RAM holds,
    call flush_rows             ; then moves its own copy
    pop de
    push de
    call vdc_scroll_up
    pop de
    jr .rows
.many:
    ld a,1
    ld (all_dirty),a
.soft:
    ld hl,(soft_de)             ; this region marked dirty already in this
    or a                        ; pass (fill_row keeps the bottom row dirty)
    sbc hl,de
    jr z,.rows
    ld (soft_de),de
    call dirty_range
.rows:
    call rot_up
.erase:
    ld a,e
    jp fill_row

; scroll_down1: D = top row, E = bottom row. Rows move down one and the
; top row is erased. Done in RAM; the region is copied at the flush.
scroll_down1:
    ld a,e
    sub d
    jr z,.erase
    call dirty_range
    call rot_down
.erase:
    ld a,d
    jp fill_row

; rot_up / rot_down: rowptr D..E rotated by one. Keep DE.
rot_up:
    ld a,e
    sub d
    ret z
    ld c,a
    ld b,0
    ld l,d
    ld h,hi(rowptr)
    ld a,(hl)
    push af
    push de
    ld d,h
    ld e,l
    inc l
    ldir
    pop de
    pop af
    ld l,e
    ld h,hi(rowptr)
    ld (hl),a
    ret
rot_down:
    ld a,e
    sub d
    ret z
    ld c,a
    ld b,0
    ld l,e
    ld h,hi(rowptr)
    ld a,(hl)
    push af
    push de
    ld d,h
    ld e,l
    dec l
    lddr
    pop de
    pop af
    ld l,d
    ld h,hi(rowptr)             ; LDDR may have left the page
    ld (hl),a
    ret

; vdc_scroll_up: on the VDC, rows D+1..E move up to D..E-1 (text and
; attributes).
vdc_scroll_up:
    ld a,e
    sub d
    call row80
    ld (cp_len),hl
    ld a,d
    call row80
    push hl
    ld de,(v_text)
    add hl,de
    call .copy
    pop hl
    ld de,(v_attr)
    add hl,de
.copy:                          ; HL = destination
    ld (cp_dst),hl
    ld de,80
    add hl,de
    ld (cp_src),hl
    jp vdc_copy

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
    ld l,ROW_MIX
    ld (hl),1                   ; the shifted-in cells may differ
    ld l,0
    push hl
    ld c,' '
    call shift_cells
    pop hl
    set 7,l                     ; the attributes, the same way
    ld a,(t_fill)
    ld c,a
    jp shift_cells

; ---------------------------------------------------------------------------
; Copies to the VDC.

; screen_flush: copy the dirty cells of every row to the VDC.
screen_flush:
    ld hl,#FFFF
    ld (soft_de),hl
    xor a
    ld (all_dirty),a
    ld (sc_count),a
    ld d,a
    ld e,SROW
; flush_rows: rows D to E.
flush_rows:
    ld a,d
.lp:
    push af
    push de
    call flush_row
    call nz,key_latch           ; a row was copied: notice keys
    call rx_poll
    pop de
    pop af
    cp e
    ret z
    inc a
    jr .lp

; flush_row: A = row: its dirty span to the VDC, then clean. Z set when
; the row was clean already.
flush_row:
    ld l,a
    set 7,l                     ; L = lo(dmin) + row
    ld h,hi(dmin)
    ld c,(hl)                   ; C = first column
    inc c
    ret z                       ; FFh: clean
    dec c
    ld (hl),#FF
    set 6,l                     ; dmax
    ld b,a                      ; B = row
    ld a,(hl)
    ld (hl),0
    sub c
    inc a
    ld (fr_len),a
    ld a,c
    ld (fr_col),a
    ld a,b
    ld (fr_row),a
    call row80
    ld b,0
    add hl,bc                   ; HL = row * 80 + first column
    ld (fr_off),hl
    ld de,(v_text)
    add hl,de
    call vdc_addr
    ld a,(fr_row)
    call row_base
    ld a,(fr_col)
    ld l,a
    push hl
    ld a,(fr_len)
    ld d,a
    call vdc_write
    ld hl,(fr_off)
    ld de,(v_attr)
    add hl,de                   ; HL = VDC attribute address
    pop de                      ; DE = row buffer + first column
    ld a,(fr_len)
    cp 8
    jr c,.bytes                 ; a few cells: byte by byte
    push de
    ld e,ROW_MIX
    ld a,(de)
    or a
    jr nz,.mixed
    ld e,ROW_ATTR
    ld a,(de)                   ; the row's one attribute, by block fill
    pop de
    ld c,a
    ld a,(fr_len)
    ld e,a
    ld d,0
    ld a,c
    call vdc_fill
    or 1                        ; NZ: copied
    ret
.mixed:
    pop de
.bytes:
    push de
    call vdc_addr
    pop hl
    set 7,l                     ; the attributes
    ld a,(fr_len)
    ld d,a
    call vdc_write
    or 1                        ; NZ: copied
    ret

; ---------------------------------------------------------------------------
; Cursor: the VDC's own, at the cursor cell.

; The cursor routines keep BC, DE and HL: term_write turns the cursor off
; with its input pointer in DE.

; cursor_on: show the cursor at (t_row, t_col), unless hidden (DECTCEM).
cursor_on:
    ld a,(c_drawn)
    or a
    ret nz
    ld a,(t_curs)
    or a
    ret z
    push bc
    push de
    push hl
    ld a,(t_row)
    ld c,a
    ld a,(t_col)
    ld b,a
    ld a,1
    ld (c_drawn),a
    ld a,c
    call row80
    ld e,b
    ld d,0
    add hl,de
    ld de,(v_text)
    add hl,de
    ld a,h
    ld e,14
    call vdc_put
    ld a,l
    inc e
    call vdc_put
    ld a,(v_r10)                ; CP/M's shape, shown
    and #1F
    or #40                      ; blinking
    jr cursor_r10

; cursor_off: hide the cursor.
cursor_off:
    ld a,(c_drawn)
    or a
    ret z
cursor_hide:
    push bc
    push de
    push hl
    xor a
    ld (c_drawn),a
    ld a,(v_r10)
    and #1F
    or #20                      ; mode 01: no cursor
cursor_r10:
    ld e,10
    call vdc_put
    pop hl
    pop de
    pop bc
    ret

; ---------------------------------------------------------------------------
; Status bar (row 24), always reverse.

; status_clear: blank bar.
status_clear:
    ld a,SROW
    call row_base
    ld b,80
.c:
    ld (hl),' '
    inc l
    djnz .c
    ld l,ROW_ATTR
    ld a,(cfg_pen)
    or A_REV+A_ALT
    ld b,80
.a:
    ld (hl),a
    inc l
    djnz .a
    ld l,ROW_MIX
    ld (hl),0
    ld a,SROW
    jp mark_dirty

; status_text: HL = ui_text string drawn on the bar from column 0; the
; rest of the bar is blanked.
status_text:
    push hl
    call status_clear
    pop hl
    ld a,SROW
    ld (ui_row),a
    xor a
    ld (ui_col),a
    jp ui_text

zero8:  defs 8,0

row_off:
    repeat 25,r
    defw (r-1)*80
    rend
