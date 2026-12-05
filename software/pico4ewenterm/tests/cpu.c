/* Execute the actual assembled Z80 code. CPC firmware calls are controlled
   stubs here; the separate ROM smoke test validates the real loader/UI. */
#include "z80.h"
#include <stdint.h>
#include <string.h>
int cpc_frame_count, g_debug_enabled;
static Z80 cpu;
static uint8_t mem[65536], keys[1024], output[8192];
static unsigned key_in,key_out,out_len;
static uint16_t ticks,print_trap;
static uint64_t cycles;
static int cancel_key;
static uint8_t (*reader)(uint16_t);
static void (*writer)(uint16_t,uint8_t);
static uint8_t mr(void *ctx,uint16_t p) {(void)ctx;return mem[p];}
static void mw(void *ctx,uint16_t p,uint8_t v) {(void)ctx;mem[p]=v;}
static uint8_t ir(void *ctx,uint16_t p) {(void)ctx;return reader?reader(p):255;}
static void iw(void *ctx,uint16_t p,uint8_t v) {(void)ctx;if(writer)writer(p,v);}
static void ret(void) {cpu.pc=mem[cpu.sp]|mem[(uint16_t)(cpu.sp+1)]<<8;cpu.sp+=2;}
void setup(uint8_t (*r)(uint16_t),void (*w)(uint16_t,uint8_t)) {
    reader=r;writer=w;memset(mem,0,sizeof mem);z80_init(&cpu);
    key_in=key_out=out_len=0;ticks=print_trap=0;cancel_key=0;cycles=0;
}
void load(uint16_t at,const uint8_t *p,unsigned n) {memcpy(mem+at,p,n);}
uint8_t *memory(void) {return mem;}
void keyboard(const uint8_t *p,unsigned n) {for(unsigned i=0;i<n;++i)keys[key_in++%1024]=p[i];}
void cancellation(int on) {cancel_key=on;}
void trap_print(uint16_t at) {print_trap=at;}
void clock_set(uint16_t value) {ticks=value;}
uint64_t clock_cycles(void) {return cycles;}
unsigned output_size(void) {return out_len;}
uint8_t *output_bytes(void) {return output;}
uint16_t reg(unsigned i) {switch(i) {case 0:return cpu.af;case 1:return cpu.bc;case 2:return cpu.de;case 3:return cpu.hl;case 4:return cpu.pc;default:return cpu.sp;}}
int run(uint16_t pc,uint16_t af,uint16_t bc,uint16_t de,uint16_t hl,unsigned limit) {
    cpu.pc=pc;cpu.af=af;cpu.bc=bc;cpu.de=de;cpu.hl=hl;cpu.sp=0x6000;
    mem[0x6000]=mem[0x6001]=255;
    Z80Bus bus={.mem_read=mr,.mem_write=mw,.io_read=ir,.io_write=iw};
    for(unsigned i=0;i<limit;++i) {
        if(cpu.pc==0xffff)return 0;
        if(cpu.pc==0xbd0d) {cpu.hl=++ticks;cpu.de=0;ret();continue;}
        if(cpu.pc==0xbb1e) {cpu.f=(cancel_key && (cpu.a==21 || cpu.a==66))?0:Z80_FLAG_Z;ret();continue;}
        if(cpu.pc==0xbb09 || cpu.pc==0xbb06) {
            if(key_in!=key_out) {cpu.a=keys[key_out++%1024];cpu.f=Z80_FLAG_C;}
            else {if(cpu.pc==0xbb06)return 2;cpu.f=0;}
            ret();continue;
        }
        if(cpu.pc==0xbb5a || (print_trap && cpu.pc==print_trap)) {
            if(out_len<sizeof output)output[out_len++]=cpu.a;
            ret();continue;
        }
        if(cpu.pc==0xbb2a) {cpu.a=27;ret();continue;}
        if(cpu.pc==0xb903) {cpu.a=0;ret();continue;}
        if(cpu.pc==0xb90c || cpu.pc==0xbb27 || cpu.pc==0xbc0e || cpu.pc==0xbc14 || cpu.pc==0xbc05 || cpu.pc==0xbc32 || cpu.pc==0xbc35 || cpu.pc==0xbd19 || cpu.pc==0xbc4d || cpu.pc==0xbd0a || cpu.pc==0xbcdd || cpu.pc==0xbcd7) {ret();continue;}
        if(cpu.pc>=0xb800 && cpu.pc<0xc000)return 3;
        cycles+=z80_step(&cpu,&bus);
    }
    return 1;
}
