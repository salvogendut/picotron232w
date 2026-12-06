; term.s - ANSI/VT100 and plain ASCII terminal emulation.
;
; term_write renders the bytes at DE up to the NUL whose address + 1 is in
; t_endp1. Printable runs go through an unrolled loop that keeps the screen
; pointer in HL and the remaining columns in IXL; everything else drops to
; a byte-at-a-time state machine and comes back as soon as it can.

CL_PRINT  equ 0                 ; draw in the fast path
CL_END    equ 1                 ; NUL: end of buffer, otherwise ignored
CL_CTRL   equ 2                 ; C0 control
CL_ESC    equ 3
CL_DEC    equ 4                 ; DEC Special Graphics substitution
CL_IGNORE equ 5

S_GROUND  equ 0
S_ESC     equ 1
S_CSI     equ 2
S_CHARSET equ 3
S_SKIP1   equ 4
S_STRING  equ 5

; One glyph scanline: fetch plane byte (inverted for reverse video), store.
macro GROW inv
    ld a,(bc)
    if {inv}
    cpl
    endif
    ld (hl),a
mend

; The inner loop for one attribute. Exits to fast_special with A = class,
; C = byte, or to fast_eol after drawing in column 79.
macro FASTLOOP inv
@char:
    ld a,(de)
    inc de
    ld c,a
    ld b,hi(CLASS)
    ld a,(bc)
    or a
    jp nz,fast_special
    inc b
    GROW {inv}
    inc b
    set 3,h
    GROW {inv}
    inc b
    set 4,h
    GROW {inv}
    inc b
    res 3,h
    GROW {inv}
    inc b
    set 5,h
    GROW {inv}
    inc b
    set 3,h
    GROW {inv}
    inc b
    res 4,h
    GROW {inv}
    inc b
    res 3,h
    GROW {inv}
    res 5,h
    inc l
    jr z,@carry
@next:
    dec ixl
    jr nz,@char
    jp fast_eol
@carry:
    inc h
    res 3,h
    jr @next
mend

; ---------------------------------------------------------------------------
term_write:
    call cursor_off
tw_next:
    ld a,(p_state)
    or a
    jp nz,tw_slow
    ld a,(t_wrap)
    or a
    jp nz,tw_slow
    ld a,(t_mode)
    cp 2
    jp nc,tw_slow
    call cur_addr
    ld a,(t_col)
    neg
    add a,80
    ld ixl,a
    ld a,(t_mode)
    or a
    jp nz,fast_inv
fast_plain:
    FASTLOOP 0
fast_inv:
    FASTLOOP 1

fast_special:
    ld b,a
    ld a,80
    sub ixl
    ld (t_col),a
    ld a,b
    jr tw_ground

fast_eol:
    ld a,79
    ld (t_col),a
    ld a,(t_awm)
    ld (t_wrap),a
    jp tw_next

; One byte through the state machine.
tw_slow:
    ld a,(de)
    inc de
    ld c,a
    ld b,hi(CLASS)
    ld a,(bc)
    cp CL_END
    jr z,tw_nul
    ld b,a
    ld a,(p_state)
    or a
    jp nz,tw_state
    ld a,b
tw_ground:                      ; A = class, C = byte
    or a
    jr z,tw_print
    cp CL_END
    jr z,tw_nul
    cp CL_CTRL
    jr z,tw_ctrl
    cp CL_ESC
    jr z,tw_esc
    cp CL_DEC
    jr z,tw_dec
    jp tw_next
tw_nul:
    ld hl,(t_endp1)
    or a
    sbc hl,de
    ret z
    jp tw_next
tw_print:
    ld a,c
    call put_glyph
    jp tw_next
tw_dec:
    ld a,c
    sub #5F
    ld l,a
    ld h,0
    ld bc,dec_map
    add hl,bc
    ld a,(hl)
    call put_glyph
    jp tw_next
tw_ctrl:
    push de
    ld a,c
    call do_ctrl
    pop de
    jp tw_next
tw_esc:
    ld a,S_ESC
    ld (p_state),a
    jp tw_next

; Inside a sequence: B = class, C = byte.
tw_state:
    ld a,b
    cp CL_CTRL
    jr nz,.notctl
    ld a,c
    cp 24                       ; CAN and SUB abandon the sequence
    jr z,.abort
    cp 26
    jr z,.abort
    ld a,(p_state)
    cp S_STRING
    jr nz,.exec
    ld a,c
    cp 7                        ; BEL ends an OSC string
    jr z,.abort
    jp tw_next
.exec:
    push de
    ld a,c
    call do_ctrl                ; C0 controls act even mid-sequence
    pop de
    jp tw_next
.abort:
    xor a
    ld (p_state),a
    jp tw_next
.notctl:
    cp CL_ESC
    jr nz,.byte
    ld a,S_ESC                  ; ESC restarts (also ends strings: ST)
    ld (p_state),a
    jp tw_next
.byte:
    ld a,(p_state)
    dec a
    jp z,st_esc
    dec a
    jp z,st_csi
    dec a
    jp z,st_charset
    dec a
    jp z,st_skip1
    jp tw_next                  ; S_STRING swallows

; ---------------------------------------------------------------------------
; put_glyph: A = glyph. Draws at the cursor with the current attributes,
; honouring a pending wrap, and advances.
put_glyph:
    ld b,a
    ld a,(t_wrap)
    or a
    jr z,.nowrap
    xor a
    ld (t_wrap),a
    ld (t_col),a
    push bc
    push de
    call t_index
    pop de
    pop bc
.nowrap:
    push de
    call cur_addr
    ld a,(t_mode)
    ld e,a
    ld a,b
    call draw_glyph
    pop de
    ld a,(t_col)
    cp 79
    jr z,.eol
    inc a
    ld (t_col),a
    ret
.eol:
    ld a,(t_awm)
    ld (t_wrap),a
    ret

; ---------------------------------------------------------------------------
; do_ctrl: A = C0 control code. May clobber everything but IX.
do_ctrl:
    cp 13
    jr z,ctl_cr
    cp 10
    jr z,ctl_lf
    cp 8
    jr z,ctl_bs
    cp 9
    jr z,ctl_ht
    cp 7
    jr z,ctl_bel
    cp 11
    jr z,ctl_lf
    cp 12
    jr z,ctl_ff
    ld b,a
    ld a,(t_emul)
    or a
    ret nz                      ; ASCII: nothing else
    ld a,b
    cp 14
    jr z,ctl_so
    cp 15
    jr z,ctl_si
    ret
ctl_cr:
    xor a
    ld (t_col),a
    ld (t_wrap),a
    ret
ctl_lf:
    xor a
    ld (t_wrap),a
    jp t_index
ctl_bs:
    xor a
    ld (t_wrap),a
    ld a,(t_col)
    or a
    ret z
    dec a
    ld (t_col),a
    ret
ctl_ht:
    xor a
    ld (t_wrap),a
    ld a,(t_col)
    or 7
    inc a
    cp 80
    jr c,.set
    ld a,79
.set:
    ld (t_col),a
    ret
ctl_ff:
    jp t_clear_screen
ctl_bel:
    ld hl,bel_sound
    jp SOUND_QUEUE
ctl_so:
    ld a,1
    jr ctl_shift
ctl_si:
    xor a
ctl_shift:
    ld (t_gl),a
    jp charset_update

; t_index: line feed with scrolling inside the region.
t_index:
    ld a,(t_bot)
    ld e,a
    ld a,(t_row)
    cp e
    jr z,.scroll
    cp 24
    ret z
    inc a
    ld (t_row),a
    ret
.scroll:
    ld a,(t_top)
    ld d,a
    jp scroll_up1

; t_rindex: reverse line feed.
t_rindex:
    ld a,(t_top)
    ld d,a
    ld a,(t_row)
    cp d
    jr z,.scroll
    or a
    ret z
    dec a
    ld (t_row),a
    ret
.scroll:
    ld a,(t_bot)
    ld e,a
    jp scroll_down1

; ---------------------------------------------------------------------------
; ESC <byte>
st_esc:
    xor a
    ld (p_state),a
    ld a,c
    cp '['
    jr z,.csi
    cp ']'
    jr z,.string
    cp 'P'
    jr z,.string
    cp 'X'
    jr z,.string
    cp '^'
    jr z,.string
    cp '_'
    jr z,.string
    cp '('
    jr z,.charset
    cp ')'
    jr z,.charset
    cp '*'
    jr z,.charset
    cp '+'
    jr z,.charset
    cp '#'
    jr z,.skip
    cp ' '
    jr z,.skip
    cp '%'
    jr z,.skip
    push de
    call .final
    pop de
    jp tw_next
.final:
    cp '7'
    jp z,t_save_full
    cp '8'
    jp z,t_restore_full
    cp 'D'
    jp z,t_index
    cp 'E'
    jr z,.nel
    cp 'M'
    jp z,t_rindex
    cp 'c'
    jp z,t_full_reset
    ret
.nel:
    xor a
    ld (t_col),a
    ld (t_wrap),a
    jp t_index
.csi:
    xor a
    ld (p_priv),a
    ld (p_inter),a
    ld (p_n),a
    ld hl,p_val
    ld b,8
.clr:
    ld (hl),a
    inc hl
    djnz .clr
    ld a,S_CSI
    ld (p_state),a
    jp tw_next
.string:
    ld a,S_STRING
    ld (p_state),a
    jp tw_next
.charset:
    ld (p_inter),a
    ld a,S_CHARSET
    ld (p_state),a
    jp tw_next
.skip:
    ld a,S_SKIP1
    ld (p_state),a
    jp tw_next

st_skip1:
    xor a
    ld (p_state),a
    jp tw_next

; ESC ( ) <designator>: '0' selects DEC Special Graphics, anything else
; ASCII. G2/G3 are accepted and ignored.
st_charset:
    xor a
    ld (p_state),a
    ld a,c
    cp '0'
    ld b,1
    jr z,.got
    ld b,0
.got:
    ld a,(p_inter)
    cp '('
    jr nz,.g1
    ld a,b
    ld (t_g0),a
    jr .apply
.g1:
    cp ')'
    jp nz,tw_next
    ld a,b
    ld (t_g1),a
.apply:
    push de
    call charset_update
    pop de
    jp tw_next

; ---------------------------------------------------------------------------
; CSI parameter bytes, intermediates and final.
st_csi:
    ld a,c
    sub '0'
    cp 10
    jr c,.digit
    ld a,c
    cp ';'
    jr z,.semi
    cp ':'
    jr z,.semi
    cp #3C
    jr c,.inter
    cp #40
    jr c,.priv
    cp #7F
    jp nc,tw_next
    xor a
    ld (p_state),a
    push de
    ld a,c
    call csi_exec
    pop de
    jp tw_next
.inter:
    cp #20
    jp c,tw_next
    cp #30
    jp nc,tw_next
    ld (p_inter),a
    jp tw_next
.priv:
    ld (p_priv),a
    jp tw_next
.digit:
    ld b,a
    ld a,(p_n)
    ld l,a
    ld h,0
    push de
    ld de,p_val
    add hl,de
    pop de
    ld a,(hl)
    cp 26
    jr nc,.sat
    ld c,a
    add a,a
    add a,a
    add a,c
    add a,a
    add a,b
    jr nc,.store
.sat:
    ld a,255
.store:
    ld (hl),a
    jp tw_next
.semi:
    ld a,(p_n)
    cp 7
    jp nc,tw_next
    inc a
    ld (p_n),a
    jp tw_next

; csi_exec: A = final byte (#40-#7E).
csi_exec:
    ld b,a
    ld a,(p_inter)
    or a
    ret nz
    ld a,(p_priv)
    or a
    jr z,.std
    cp '?'
    ret nz
    ld a,b
    cp 'h'
    jp z,dec_set
    cp 'l'
    jp z,dec_reset
    ret
.std:
    ld a,b
    sub #40
    add a,a
    ld l,a
    ld h,0
    ld de,csi_table
    add hl,de
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    jp (hl)

; par1: A = first parameter, 0 counted as 1.
par1:
    ld a,(p_val)
    or a
    ret nz
    inc a
    ret

clear_wrap:
    xor a
    ld (t_wrap),a
csi_none:
    ret

csi_cuu:                        ; CSI n A
    call par1
    ld b,a
    ld a,(t_top)
    ld c,a
    ld a,(t_row)
    cp c
    jr nc,.inreg
    ld c,0
.inreg:
    sub b
    jr c,.limit
    cp c
    jr nc,.set
.limit:
    ld a,c
.set:
    ld (t_row),a
    jp clear_wrap

csi_cud:                        ; CSI n B, CSI n e
    call par1
    ld b,a
    ld a,(t_bot)
    ld c,a
    ld a,(t_row)
    cp c
    jr c,.inreg
    jr z,.inreg
    ld c,24
.inreg:
    add a,b
    jr c,.limit
    cp c
    jr c,.set
    jr z,.set
.limit:
    ld a,c
.set:
    ld (t_row),a
    jp clear_wrap

csi_cuf:                        ; CSI n C, CSI n a
    call par1
    ld b,a
    ld a,(t_col)
    add a,b
    jr c,.limit
    cp 80
    jr c,.set
.limit:
    ld a,79
.set:
    ld (t_col),a
    jp clear_wrap

csi_cub:                        ; CSI n D
    call par1
    ld b,a
    ld a,(t_col)
    sub b
    jr nc,.set
    xor a
.set:
    ld (t_col),a
    jp clear_wrap

csi_cnl:                        ; CSI n E
    call csi_cud
    xor a
    ld (t_col),a
    ret

csi_cpl:                        ; CSI n F
    call csi_cuu
    xor a
    ld (t_col),a
    ret

csi_cha:                        ; CSI n G, CSI n `
    call par1
    dec a
    cp 80
    jr c,.set
    ld a,79
.set:
    ld (t_col),a
    jp clear_wrap

csi_vpa:                        ; CSI n d
    call par1
    dec a
    cp 25
    jr c,.set
    ld a,24
.set:
    ld (t_row),a
    jp clear_wrap

csi_cup:                        ; CSI r;c H, CSI r;c f
    ld a,(p_val)
    or a
    jr z,.row
    dec a
.row:
    cp 25
    jr c,.rowok
    ld a,24
.rowok:
    ld (t_row),a
    ld a,(p_val+1)
    or a
    jr z,.col
    dec a
.col:
    cp 80
    jr c,.colok
    ld a,79
.colok:
    ld (t_col),a
    jp clear_wrap

csi_ed:                         ; CSI n J
    ld a,(p_val)
    or a
    jr z,.below
    dec a
    jr z,.above
    jp t_clear_screen
.below:
    call el_right
    ld a,(t_row)
.bl:
    inc a
    cp 25
    ret z
    push af
    call fill_row
    pop af
    jr .bl
.above:
    call el_left
    xor a
.al:
    ld b,a
    ld a,(t_row)
    cp b
    ret z
    ld a,b
    push af
    call fill_row
    pop af
    inc a
    jr .al

csi_el:                         ; CSI n K
    ld a,(p_val)
    or a
    jr z,el_right
    dec a
    jr z,el_left
    ld a,(t_row)
    jp fill_row
el_right:
    ld a,(t_col)
    ld c,a
    ld a,80
    sub c
    ld b,a
    jr el_fill
el_left:
    ld a,(t_col)
    inc a
    ld b,a
    ld c,0
el_fill:                        ; C = first column, B = count
    ld a,(t_row)
    call cell_addr
    ld a,(t_fill)
    ld c,a
    jp fill_span

csi_ech:                        ; CSI n X
    call par1
    ld b,a
    ld a,(t_col)
    ld c,a
    ld a,80
    sub c
    cp b
    jr nc,el_fill
    ld b,a
    jr el_fill

; Lines within the scroll region. Ignored when the cursor is outside it.
csi_il:                         ; CSI n L
    ld hl,scroll_down1
    jr il_dl
csi_dl:                         ; CSI n M
    ld hl,scroll_up1
il_dl:
    ld (rep_fn),hl
    ld a,(t_row)
    ld b,a
    ld a,(t_top)
    cp b
    jr z,.inside
    ret nc
.inside:
    ld a,(t_bot)
    cp b
    ret c
    xor a
    ld (t_col),a
    ld (t_wrap),a
    ld a,(t_row)
    ld d,a
    jr region_repeat

csi_su:                         ; CSI n S
    ld hl,scroll_up1
    jr su_sd
csi_sd:                         ; CSI n T
    ld hl,scroll_down1
su_sd:
    ld (rep_fn),hl
    ld a,(t_top)
    ld d,a
; region_repeat: D = first row, region ends at t_bot; runs (rep_fn) par1
; times, or clears the rows when that covers them all.
region_repeat:
    ld a,(t_bot)
    ld e,a
    sub d
    inc a
    ld c,a                      ; rows in the region
    call par1
    cp c
    jr nc,.clear
    ld b,a
.lp:
    push bc
    push de
    ld hl,.ret
    push hl
    ld hl,(rep_fn)
    jp (hl)
.ret:
    pop de
    pop bc
    djnz .lp
    ret
.clear:
    ld a,d
.cl:
    push af
    push de
    call fill_row
    pop de
    pop af
    cp e
    ret z
    inc a
    jr .cl

; Characters within the cursor row, one scanline at a time via TMPROW.
csi_ich:                        ; CSI n @
    ld a,1
    jr ich_dch
csi_dch:                        ; CSI n P
    xor a
ich_dch:
    ld (sh_dir),a
    call par1
    ld b,a
    ld a,(t_col)
    ld c,a
    ld a,80
    sub c
    cp b
    jr nc,.nok
    ld b,a
.nok:
    ld a,b
    ld (sh_n),a
    xor a
    ld (t_wrap),a
    ld a,(t_row)
    ld c,0
    call cell_addr
    ld b,8
.lp:
    push bc
    push hl
    call scan_to_tmp
    call shift_tmp
    pop hl
    push hl
    call tmp_to_scan
    pop hl
    pop bc
    ld a,h
    add a,8
    ld h,a
    djnz .lp
    ret

; shift_tmp: insert (sh_dir 1) or delete (0) sh_n cells at t_col in TMPROW.
shift_tmp:
    ld a,(t_col)
    ld c,a
    ld a,(sh_n)
    ld b,a
    add a,c
    ld e,a                      ; E = col + n
    ld a,80
    sub e
    ld (sh_move),a              ; cells that move
    ld a,(sh_dir)
    or a
    jr z,.delete
    ld a,(sh_move)
    or a
    jr z,.ifill
    push bc
    ld c,a
    ld b,0
    ld hl,TMPROW+79
    ld a,(sh_n)
    ld e,a
    ld d,0
    or a
    sbc hl,de                   ; HL = last cell that moves
    ld de,TMPROW+79
    lddr
    pop bc
.ifill:
    ld a,(t_col)                ; blank col .. col+n-1
    jr .fill
.delete:
    ld a,(sh_move)
    or a
    jr z,.dfill
    push bc
    ld c,a
    ld b,0
    ld hl,TMPROW
    ld a,e
    add a,l
    ld l,a                      ; TMPROW is page aligned + &80: no carry
    push hl
    ld hl,TMPROW
    ld a,(t_col)
    add a,l
    ld l,a
    ex de,hl
    pop hl
    ldir
    pop bc
.dfill:
    ld a,80                     ; blank the last n cells
    sub b
.fill:
    ld hl,TMPROW
    add a,l
    ld l,a
    ld a,(t_fill)
.fl:
    ld (hl),a
    inc hl
    djnz .fl
    ret

; ---------------------------------------------------------------------------
csi_sgr:                        ; CSI ... m
    ld hl,p_val
    ld a,(p_n)
    inc a
    ld b,a
.lp:
    ld a,(hl)
    inc hl
    or a
    jr z,.reset
    cp 1
    jr z,.bold
    cp 4
    jr z,.ul
    cp 7
    jr z,.inv
    cp 22
    jr z,.nobold
    cp 24
    jr z,.noul
    cp 27
    jr z,.noinv
    cp 38
    jr z,.ext
    cp 48
    jr z,.extbg
    cp 49
    jr z,.bgdef
    cp 40
    jr c,.next
    cp 48
    jr c,.bg40
    cp 100
    jr c,.next
    cp 108
    jr nc,.next
    sub 100
    jr .setbg
.bg40:
    sub 40
.setbg:
    ld (t_bg),a
    jr .next
.bgdef:
    ld a,9
    jr .setbg
.reset:
    xor a
    ld (t_sgr),a
    ld a,9
    ld (t_bg),a
    jr .next
.bold:
    ld c,4
    jr .setbit
.ul:
    ld c,1
    jr .setbit
.inv:
    ld c,2
.setbit:
    ld a,(t_sgr)
    or c
    ld (t_sgr),a
    jr .next
.nobold:
    ld c,#FB
    jr .clrbit
.noul:
    ld c,#FE
    jr .clrbit
.noinv:
    ld c,#FD
.clrbit:
    ld a,(t_sgr)
    and c
    ld (t_sgr),a
    jr .next
.ext:                           ; 38;5;n or 38;2;r;g;b: skip
    call .subparams
    jr .next
.extbg:                         ; 48;5;n maps the 16 basic colours
    call .subparams
    cp 16
    jr nc,.bgdef
    and 7
    jr .setbg

.next:
    dec b
    jp nz,.lp
    jp t_update_mode
; .subparams: consumes 5;n (A = n) or 2;r;g;b (A = 255); B kept in step.
.subparams:
    dec b
    jr z,.none
    ld a,(hl)
    inc hl
    cp 5
    jr z,.five
    cp 2
    jr nz,.none
    ld c,3
.skip:
    dec b
    jr z,.none
    inc hl
    dec c
    jr nz,.skip
    ld a,255
    ret
.five:
    dec b
    jr z,.none
    ld a,(hl)
    inc hl
    ret
.none:
    inc b                       ; let the caller's DJNZ finish the list
    ld a,255
    ret

; t_update_mode: derive the drawing mode and erase byte. Mono screen: a
; light background (green, yellow, cyan, white) shows as reverse video.
t_update_mode:
    ld a,(t_bg)
    ld c,0
    cp 2
    jr c,.dark
    cp 4
    jr c,.light
    cp 6
    jr c,.dark
    cp 8
    jr nc,.dark
.light:
    ld c,1
.dark:
    ld a,(t_sgr)
    ld b,a
    and 2
    rrca
    xor c                       ; reverse video XOR light background
    bit 0,b
    jr z,.noul
    or 2
.noul:
    ld (t_mode),a
    ld a,c
    neg
    ld (t_fill),a               ; 0 or &FF
    ret

; ---------------------------------------------------------------------------
csi_dsr:                        ; CSI 5 n, CSI 6 n
    ld a,(p_val)
    cp 5
    jr z,.status
    cp 6
    ret nz
    ld a,27
    call tx_put
    ld a,'['
    call tx_put
    ld a,(t_row)
    inc a
    call tx_dec
    ld a,';'
    call tx_put
    ld a,(t_col)
    inc a
    call tx_dec
    ld a,'R'
    jp tx_put
.status:
    ld hl,msg_dsr_ok
    jp tx_str

csi_da:                         ; CSI c, CSI 0 c
    ld a,(p_val)
    or a
    ret nz
    ld hl,msg_da
    jp tx_str

csi_stbm:                       ; CSI t;b r
    ld a,(p_val)
    or a
    jr z,.top
    dec a
.top:
    ld d,a
    ld a,(p_val+1)
    or a
    jr nz,.bot
    ld a,25
.bot:
    dec a
    cp 25
    jr c,.botok
    ld a,24
.botok:
    ld e,a
    ld a,d
    cp e
    ret nc
    ld (t_top),a
    ld a,e
    ld (t_bot),a
    jp t_home

csi_scosc:                      ; CSI s
    ld a,(t_row)
    ld (sv_row),a
    ld a,(t_col)
    ld (sv_col),a
    ret
csi_scorc:                      ; CSI u
    ld a,(sv_row)
    ld (t_row),a
    ld a,(sv_col)
    ld (t_col),a
    jp clear_wrap

t_save_full:                    ; ESC 7
    call csi_scosc
    ld hl,t_sgr
    ld de,sv_attr
    ld bc,5
    ldir
    ret
t_restore_full:                 ; ESC 8
    call csi_scorc
    ld hl,sv_attr
    ld de,t_sgr
    ld bc,5
    ldir
    call t_update_mode
    jp charset_update

; DEC private modes: ?1 cursor keys, ?7 autowrap, ?25 cursor.
dec_set:
    ld c,1
    jr dec_mode
dec_reset:
    ld c,0
dec_mode:
    ld hl,p_val
    ld a,(p_n)
    inc a
    ld b,a
.lp:
    ld a,(hl)
    inc hl
    cp 25
    jr nz,.n7
    ld a,c
    ld (t_curs),a
    jr .next
.n7:
    cp 7
    jr nz,.n1
    ld a,c
    ld (t_awm),a
    jr .next
.n1:
    cp 1
    jr nz,.next
    ld a,c
    ld (t_appk),a
.next:
    djnz .lp
    ret

; ---------------------------------------------------------------------------
; charset_update: patch the class table for the charset invoked into GL.
charset_update:
    ld a,(t_emul)
    or a
    ret nz
    ld a,(t_gl)
    or a
    ld a,(t_g0)
    jr z,.g0
    ld a,(t_g1)
.g0:
    or a
    ld a,CL_PRINT
    jr z,.set
    ld a,CL_DEC
.set:
    ld hl,CLASS+#5F
    ld b,32
.lp:
    ld (hl),a
    inc l
    djnz .lp
    ret

; build_class: class table for the current emulation.
build_class:
    ld hl,CLASS
    ld (hl),CL_END
    inc l
    ld b,31
    ld a,CL_CTRL
.ctl:
    ld (hl),a
    inc l
    djnz .ctl
    ld b,95
    xor a
.prt:
    ld (hl),a
    inc l
    djnz .prt
    ld (hl),CL_IGNORE
    inc l
    ld a,(t_emul)
    or a
    ld a,CL_PRINT
    ld c,CL_ESC
    jr z,.high
    ld a,CL_IGNORE
    ld c,a
.high:
    ld b,128
.hi:
    ld (hl),a
    inc l
    djnz .hi
    ld a,c
    ld (CLASS+27),a
    jp charset_update

; ---------------------------------------------------------------------------
t_home:
    xor a
    ld (t_row),a
    ld (t_col),a
    ld (t_wrap),a
    ret

t_clear_screen:
    ld a,(t_fill)
    call cls_all
    jr t_home

; t_reset: power-on terminal state (screen untouched).
t_reset:
    ld hl,t_defaults
    ld de,t_state
    ld bc,t_state_len
    ldir
    xor a
    ld (p_state),a
    call t_update_mode
    jp build_class

t_full_reset:                   ; ESC c
    call t_reset
    jr t_clear_screen

; term_print: HL = NUL-terminated string through the emulator.
term_print:
    push hl
    xor a
    ld bc,0
    cpir
    ld (t_endp1),hl
    pop de
    jp term_write
