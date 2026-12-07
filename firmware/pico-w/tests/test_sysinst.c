/* Exercise real menu + journal, including interrupted writes and legacy data. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "sysinst.h"
#include "pn_store.h"
#include "protocol.h"
#include "version.h"

static uint8_t flash[8192];
static unsigned programs,erases,joins,status_calls,program_limit=256;
static bool program_bad_readback;
static int failed_erase_offset=-1;
static unsigned reset_requests;
static bool reset_ok;
static char output[32768];
static size_t output_size;
static sysinst ui;
static uint8_t join_result;
static bool connected=true;
static bool bridge_on;
static bool set_bridge(bool enable) {bridge_on=enable;return true;}
/* Minimal 80x24 VT display for visible field-editing behavior. Deferred wrap
   and backspace at column 1 follow a real terminal, not the UI implementation. */
static char screen[24][80],csi[24];
static unsigned screen_row,screen_col,csi_used,escape_state;
static void terminal(unsigned char c) {
    if(escape_state==1) {escape_state=c=='['?2:0;csi_used=0;return;}
    if(escape_state==2) {
        if(c>=0x40 && c<=0x7e) {
            csi[csi_used]=0;
            if(c=='H') {
                unsigned row=1,col=1;(void)sscanf(csi,"%u;%u",&row,&col);
                assert(row>=1 && row<=24 && col>=1 && col<=80);
                screen_row=row-1;screen_col=col-1;
            }else if(c=='J' && !strcmp(csi,"2"))memset(screen,' ',sizeof screen);
            else if(c=='K' && !strcmp(csi,"2"))memset(screen[screen_row],' ',80);
            escape_state=0;
        }else {assert(csi_used+1<sizeof csi);csi[csi_used++]=(char)c;}
        return;
    }
    if(c==27) {escape_state=1;return;}
    if(c=='\b') {if(screen_col)--screen_col;return;}
    if(c=='\r') {screen_col=0;return;}
    if(c=='\n') {++screen_row;}
    else if(c>=32) {
        if(screen_col==80) {screen_col=0;++screen_row;}
        if(screen_row==24) {memmove(screen,screen+1,23*80);memset(screen[23],' ',80);screen_row=23;}
        screen[screen_row][screen_col++]=(char)c;
    }
    if(screen_row==24) {memmove(screen,screen+1,23*80);memset(screen[23],' ',80);screen_row=23;}
}
static unsigned visible_masks(void) {
    unsigned n=0;for(unsigned r=0;r<24;++r)for(unsigned c=0;c<80;++c)n+=screen[r][c]=='*';return n;
}
static void check_frame(const char *title) {
    char heading[81]={0};
    memcpy(heading,screen[0],80);
    assert(strstr(heading,title));
    for(unsigned row=1;row<24;++row) {
        char edge=screen[row][0];
        assert((edge=='+' || edge=='|') && screen[row][78]==edge && screen[row][79]==' ');
    }
    assert(screen[23][0]=='+' && screen[23][1]=='-');
}
static void emit(const char *text) {
    size_t n=strlen(text);assert(output_size+n<sizeof output);
    memcpy(output+output_size,text,n+1);output_size+=n;
    while(*text)terminal((unsigned char)*text++);
}
static void clear_output(void) {output_size=0;output[0]=0;}
static void load(pn_settings *s) {pn_settings_defaults(s);(void)pn_settings_load(s);}
static uint8_t join(const pn_settings *s) {++joins;return s->ssid[0]?join_result:PN_BAD_ARGUMENT;}
static void status(sysinst_status *s) {
    ++status_calls;memset(s,0,sizeof *s);
    s->connected=s->radio=connected;s->link=connected?3:0;
    if(connected) {
        strcpy(s->ssid,"Live AP\033[31m");s->ip[0]=192;s->ip[2]=2;s->ip[3]=42;
        s->rssi=-42;s->bssid_valid=true;memset(s->bssid,0x55,6);
    }
    s->baud=57600;s->actual_baud=57601;
    s->bridge.enabled=s->bridge.listening=bridge_on;s->bridge.port=65535;
}
static void reset_board(void) {++reset_requests;reset_ok=pn_store_init(true);}
static const sysinst_ops ops={emit,load,pn_settings_save,join,status,set_bridge,reset_board};
const uint8_t *pn_store_flash(void) {return flash;}
bool pn_store_erase(unsigned at) {
    assert(at==0 || at==4096);++erases;
    if((int)at!=failed_erase_offset)memset(flash+at,255,4096);
    return true; /* also model a silent erase failure caught by readback */
}
bool pn_store_program(unsigned at,const uint8_t *page) {
    assert(at%256==0 && at+256<=sizeof flash);++programs;
    for(unsigned i=0;i<program_limit;++i) {assert(flash[at+i]==255);flash[at+i]&=page[i];}
    if(program_bad_readback)flash[at+200]=0; /* outside CRC; full-page verify must catch this */
    return program_limit==256;
}
/* No networking is involved in these UI/store tests. */
void pn_net_init(void) { }
void pn_net_reset(void) { }
void pn_net_poll(bool active) {(void)active;}
void pn_net_command(const pn_frame *f) {(void)f;}
uint32_t pn_millis(void) {return 0;}
static void input(const char *text) {while(*text)sysinst_input(&ui,(unsigned char)*text++);}
static void open_ui(void) {clear_output();sysinst_open(&ui,&ops);}
static void key(int c) {clear_output();sysinst_input(&ui,c);}
static void empty_store(void) {memset(flash,255,sizeof flash);program_limit=256;pn_store_init(false);}
static void legacy_record(void) {
    memset(flash,255,sizeof flash);memcpy(flash,"PND4",4);pn_put32(flash+4,42);pn_put32(flash+8,57600);
    memset(flash+12,0,98);strcpy((char *)flash+12,"Old AP");strcpy((char *)flash+45,"legacy-secret");
    pn_put16(flash+126,pn_crc(flash,126));pn_store_init(false);
}
static void check_defaults(const pn_settings *s) {
    assert(!s->ssid[0] && !s->password[0] && s->auto_join);
    assert(s->startup_mode==START_RS232 && s->serial_baud==115200 && s->baud==9600);
    assert(s->bridge_port==DEFAULT_BRIDGE_PORT);
}
static void test_bridge_boot_option(void) {
    pn_settings saved;
    empty_store();bridge_on=false;open_ui();
    assert(strstr(output,"[7] Start bridge at boot OFF"));
    key('3');key('4');assert(ui.draft.startup_mode==START_PERRYNET);
    unsigned n=programs;
    key('7');assert(strstr(output,"[7] Start bridge at boot ON"));
    assert(ui.dirty && ui.draft.startup_mode==START_BRIDGE && !ui.draft.auto_join);
    assert(!bridge_on && programs==n);
    key('R');assert(!ui.dirty && ui.draft.startup_mode==START_RS232);
    key('7');key('S');
    assert(!bridge_on && pn_settings_load(&saved) && saved.startup_mode==START_BRIDGE);
    key('V');assert(strstr(output,"Saved power-on: TCP / RS232 bridge"));
    sysinst_close(&ui);assert(pn_store_init(false));open_ui();
    assert(strstr(output,"[7] Start bridge at boot ON"));
    bridge_on=true;key('7');key('S');
    assert(bridge_on && pn_settings_load(&saved) && saved.startup_mode==START_RS232);
    sysinst_close(&ui);assert(pn_store_init(false));open_ui();
    assert(strstr(output,"[7] Start bridge at boot OFF"));
    sysinst_close(&ui);bridge_on=false;
}
static void test_factory_reset(void) {
    pn_settings saved;
    legacy_record();load(&saved);
    saved.startup_mode=START_BRIDGE;saved.serial_baud=300;saved.bridge_port=65535;saved.auto_join=false;
    for(unsigned i=0;i<16;++i)assert(pn_settings_save(&saved)==PN_OK);
    assert(pn_settings_save(&saved)==PN_BUSY);

    open_ui();assert(strstr(output,"[D] Factory defaults"));
    input("61\r");assert(ui.dirty && ui.draft.bridge_port==1);
    unsigned n=programs,e=erases;
    input("dn");input("d\r\n");input("d\003");
    assert(!reset_requests && ui.dirty && ui.draft.bridge_port==1);
    key('D');sysinst_close(&ui);assert(!reset_requests);
    open_ui();input("VDY"); /* Status is read-only. */
    assert(!reset_requests && programs==n && erases==e);
    input("B61\rd");assert(ui.dirty && strstr(output,"reboot?"));
    key('y');assert(reset_requests==1 && reset_ok && !ui.active);
    for(size_t i=0;i<sizeof ui;++i)assert(((uint8_t *)&ui)[i]==0);
    load(&saved);check_defaults(&saved);
    /* Only the first new defaults record remains. Both old credentials and
       the full journal disappeared, and all 16 normal saves are available. */
    assert(!memcmp(flash,"PND4",4));
    for(unsigned i=12;i<110;++i)assert(flash[i]==0);
    for(unsigned i=PN_STORE_PAGE;i<sizeof flash;++i)assert(flash[i]==0xff);
    for(unsigned i=0;i<16;++i)assert(pn_settings_save(&saved)==PN_OK);
    assert(pn_store_init(false));load(&saved);check_defaults(&saved);

    /* Before the new record commits, a failed write preserves the old one.
       Once committed, a failed erase cannot bring the old settings back. */
    legacy_record();program_limit=24;assert(!pn_store_init(true));
    program_limit=256;assert(pn_store_init(false));load(&saved);
    assert(!strcmp(saved.password,"legacy-secret"));
    failed_erase_offset=0;assert(!pn_store_init(true));
    failed_erase_offset=-1;assert(pn_store_init(false));load(&saved);check_defaults(&saved);
    for(unsigned i=0;i<PN_STORE_SECTOR;++i)assert(flash[i]==0xff);
}
static void check_local_reply(network_bridge *bridge, uint8_t opcode, uint8_t status,
                              const uint8_t *expected, size_t expected_size) {
    uint8_t byte, reply[128];
    size_t size=0;
    assert(pn_send(opcode,42,0,NULL,0));
    while (bridge_read(&bridge->from_net,&byte))
        assert(bridge_write(&bridge->to_net,&byte,1));
    pn_poll();
    while (bridge_read(&bridge->from_net,&byte)) {
        assert(size<sizeof reply);
        reply[size++]=byte;
    }
    assert(pn_ack(42,0,status,expected,expected_size));
    assert(bridge_count(&bridge->from_net)==size);
    for (size_t i=0;i<size;++i)
        assert(bridge_read(&bridge->from_net,&byte) && byte==reply[i]);
}
static void test_rs232_discovery(void) {
    network_bridge bridge={0};
    legacy_record();
    pn_init(&bridge);
    bridge.request=1;
    pn_poll();
    bridge_clear(&bridge.from_net); /* Consume the route's initial READY event. */
    const uint8_t hello[]="\x01\x00\x00\x02\x00\x00\x00\x00\x00\x00" "PICOTRON Pico RS232";
    const uint8_t offline[28]={0};
    check_local_reply(&bridge,1,PN_OK,hello,sizeof hello);
    check_local_reply(&bridge,0x14,PN_OK,offline,sizeof offline);
    check_local_reply(&bridge,0x10,PN_UNSUPPORTED,NULL,0); /* saved Wi-Fi profile */
    check_local_reply(&bridge,0x12,PN_UNSUPPORTED,NULL,0); /* join */
    check_local_reply(&bridge,0x30,PN_UNSUPPORTED,NULL,0); /* TCP open */
    puts("RS232 discovery: PASS (local HELLO, offline status, network requests unsupported)");
}
static void test_rs232_setup(void) {
    pn_settings original, saved;
    legacy_record();
    load(&original);
    original.startup_mode=START_BRIDGE;
    original.bridge_port=3600;
    original.auto_join=false;
    assert(pn_settings_save(&original)==PN_OK);
    open_ui();
    check_frame("rs232.1");
    assert(strstr(output,"RS232 only") && !strstr(output,"[B] Enable") && !strstr(output,"Old AP"));
    for (const char *shortcut="123467BJOF"; *shortcut; ++shortcut) key(*shortcut);
    assert(!ui.dirty && joins==0 && !bridge_on);
    input("53S");
    assert(!ui.dirty && pn_settings_load(&saved) && saved.serial_baud==9600);
    key('V');
    check_frame("Status");
    assert(strstr(output,"Saved power-on: RS232 / DB9, 9600") && !strstr(output,"SSID"));
    input("BDY");
    assert(reset_ok && pn_settings_load(&saved) && saved.serial_baud==115200);
    assert(saved.startup_mode==START_BRIDGE && saved.bridge_port==3600 && !saved.auto_join);
    assert(saved.baud==original.baud && !strcmp(saved.ssid,original.ssid));
    assert(!strcmp(saved.password,original.password));
    puts("RS232 setup: PASS (baud, status, disabled network actions, preserved Pico W settings)");
}
int main(void) {
    if (PICOTRON_RS232_ONLY) {
        test_rs232_discovery();
        test_rs232_setup();
        return 0;
    }
    pn_settings saved;
    empty_store();open_ui();
    check_frame("(c) salvogendut 2026");
    unsigned choice_col=screen_col;
    sysinst_poll(&ui,1000);assert(screen_row==22 && screen_col==choice_col);
    assert(ui.active && !ui.dirty && ui.draft.auto_join && ui.draft.serial_baud==115200 && !ui.draft.startup_mode);
    assert(strstr(output,"&FBD0") && strstr(output,"&FBD1") && strstr(output,"LOCAL ECHO OFF"));
    key('J');assert(strstr(output,"No saved SSID"));
    unsigned n=programs;key('S');assert(programs==n && strstr(output,"No changes"));
    input("1New AP\r\n");assert(ui.dirty && !strcmp(ui.draft.ssid,"New AP"));
    assert(!pn_settings_load(&saved));
    key('2');
    for(unsigned i=0;i<63;++i)sysinst_input(&ui,'x');
    assert(visible_masks()==63 && screen_row==22);
    check_frame("sysinst setup");
    for(unsigned i=0;i<63;++i)sysinst_input(&ui,127);
    assert(visible_masks()==0 && ui.used==0);
    input("Never-show-me!\177?\r\n");
    assert(!strcmp(ui.draft.password,"Never-show-me?"));
    assert(!strstr(output,"Never-show") && strstr(output,"********"));
    key('J');assert(strstr(output,"Save or reload"));
    key('3');key('4');input("53");
    assert(!ui.draft.auto_join && ui.draft.startup_mode==1 && ui.draft.serial_baud==9600);
    n=erases;key('S');assert(!ui.dirty && erases==n && strstr(output,"Saved and verified"));
    assert(pn_settings_load(&saved) && saved.serial_baud==9600 && saved.startup_mode==1 && !saved.auto_join);
    assert(!strcmp(saved.password,"Never-show-me?"));
    n=joins;key('J');assert(joins==n+1 && strstr(output,"Joining saved"));
    join_result=PN_CONNECT_FAILED;key('J');assert(strstr(output,"join failed"));join_result=PN_OK;
    key('V');assert(strstr(output,"Status (live, read-only)") && strstr(output,"Connected AP (SSID) : Live AP?[31m"));
    check_frame("Status (live, read-only)");
    assert(strstr(output,"Saved Wi-Fi SSID: New AP") && strstr(output,"192.0.2.42") && strstr(output,"Signal: -42 dBm"));
    assert(strstr(output,"RS232 baud : 57600") && strstr(output,"Saved power-on: Wi-Fi / PerryNet, RS232 9600"));
    assert(!strstr(output,"Never-show") && !strstr(output,"\033[31m"));
    n=programs;key('S');assert(programs==n); /* status cannot edit or save */
    connected=false;clear_output();sysinst_poll(&ui,2000);
    assert(!strstr(output,"\033[2J") && !memcmp(screen[11]+2,"Join target (SSID) : (none)",27));
    check_frame("Status (live, read-only)");
    key('R');assert(strstr(output,"Wi-Fi : off") && strstr(output,"0.0.0.0") && !strstr(output,"Connected AP"));
    key('B');assert(ui.active && !ui.dirty);connected=true;
    key('Q');assert(!ui.active);
    for(size_t i=0;i<sizeof ui;++i)assert(((uint8_t *)&ui)[i]==0);
    pn_store_init(false);open_ui();assert(ui.draft.serial_baud==9600 && !strcmp(ui.draft.ssid,"New AP"));
    /* No writes or menu actions from cursor/function keys. */
    n=programs;input("\033OS\033[3~");assert(programs==n && !ui.dirty);
    key('2');input("secret-draft");sysinst_input(&ui,3);
    assert(!ui.dirty && !strcmp(ui.draft.password,"Never-show-me?"));
    assert(!strstr(output,"secret-draft"));
    for(size_t i=0;i<sizeof ui.input;++i)assert(ui.input[i]==0);
    key('2');input("short\r");assert(!ui.dirty && strstr(output,"8-63"));
    key('1');for(unsigned i=0;i<33;++i)sysinst_input(&ui,'a');sysinst_input(&ui,'\r');
    assert(!strcmp(ui.draft.ssid,"New AP") && strstr(output,"Input too long"));
    key('2');for(unsigned i=0;i<64;++i)sysinst_input(&ui,'x');sysinst_input(&ui,'\n');
    assert(!ui.dirty && !strcmp(ui.draft.password,"Never-show-me?"));
    key('1');input("bad\xff\r");assert(!ui.dirty && !strcmp(ui.draft.ssid,"New AP"));
    key('1');input("cleared\025New name\r");assert(!strcmp(ui.draft.ssid,"New name"));
    key('Q');assert(ui.active);key('N');assert(ui.active && ui.dirty);
    key('R');assert(!ui.dirty && !strcmp(ui.draft.ssid,"New AP"));
    key('O');key('N');assert(!ui.dirty && ui.draft.password[0]);
    key('O');key('Y');assert(ui.dirty && !ui.draft.password[0]);
    key('F');key('Y');assert(!ui.draft.ssid[0]);
    key('Q');key('Y');assert(!ui.active);
    open_ui();assert(!strcmp(ui.draft.ssid,"New AP"));
    /* Status refresh keeps the input caret untouched and handles timer wrap. */
    n=status_calls;sysinst_poll(&ui,1000);assert(status_calls==n+1);
    key('2');n=status_calls;sysinst_poll(&ui,3000);assert(status_calls==n);
    input("another-secret");sysinst_close(&ui);
    for(size_t i=0;i<sizeof ui;++i)assert(((uint8_t *)&ui)[i]==0);
    open_ui();sysinst_poll(&ui,UINT32_MAX-10);n=status_calls;sysinst_poll(&ui,1010);assert(status_calls==n+1);
    /* Exhaustion and failed readback must never report success. */
    pn_store_init(false);for(unsigned i=0;i<16;++i)assert(pn_settings_save(&saved)==PN_OK);
    key('3');key('S');assert(ui.dirty && strstr(output,"Save area full"));
    pn_store_init(false);program_bad_readback=true;key('S');assert(ui.dirty && strstr(output,"Save failed"));
    program_bad_readback=false;key('S');assert(!ui.dirty && strstr(output,"Saved and verified"));
    /* Read old records, retain credential bytes, and persist the extension. */
    legacy_record();load(&saved);
    assert(saved.baud==57600 && saved.serial_baud==115200 && saved.auto_join && saved.startup_mode==0);
    assert(!strcmp(saved.ssid,"Old AP") && !strcmp(saved.password,"legacy-secret"));
    saved.serial_baud=31250;saved.startup_mode=1;saved.auto_join=false;
    assert(pn_settings_save(&saved)==PN_OK);
    assert(!memcmp(flash+4096+110,"S1",2) && pn_crc(flash+4096,126)==pn_u16(flash+4096+126));
    pn_store_init(false);load(&saved);assert(saved.serial_baud==31250 && saved.startup_mode==1 && !saved.auto_join);
    /* A valid CRC cannot make an invalid extension override the prior record. */
    for(unsigned field=0;field<4;++field) {
        legacy_record();assert(pn_settings_save(&saved)==PN_OK);
        uint8_t *p=flash+4096;p[(unsigned[]){110,112,116,117}[field]]=0x7f;pn_put16(p+126,pn_crc(p,126));
        pn_store_init(false);pn_settings checked;load(&checked);
        assert(checked.serial_baud==115200 && checked.auto_join && checked.startup_mode==0);
    }
    /* NOR power loss at every byte boundary retains the old record or a
       complete CRC-checked new one; boot always erases the other sector. */
    for(unsigned cut=0;cut<256;++cut) {
        legacy_record();program_limit=cut;assert(pn_settings_save(&saved)==PN_IO_ERROR);
        program_limit=256;pn_store_init(false);pn_settings recovered;load(&recovered);
        assert(!strcmp(recovered.ssid,"Old AP") && !strcmp(recovered.password,"legacy-secret"));
        assert(recovered.serial_baud==115200 || recovered.serial_baud==31250);
        assert(pn_settings_save(&saved)==PN_OK);
    }
    /* Render untrusted stored SSIDs without terminal control injection. */
    strcpy(saved.ssid,"AP\033[31m\n");assert(pn_settings_save(&saved)==PN_OK);open_ui();
    assert(strstr(output,"AP?[31m?") && !strstr(output,"\033[31m") && !strstr(output,"legacy-secret"));
    /* Setup's rate list must exactly match the actual DB9 protocol support. */
    for(uint32_t rate=0;rate<=230400;++rate)assert(pn_serial_baud_supported(rate)==protocol_baud_supported(rate));
    saved.serial_baud=12345;assert(pn_settings_save(&saved)==PN_BAD_ARGUMENT);
    empty_store();open_ui();assert(ui.draft.bridge_port==2323);
    input("60\r665536\r61x\r6999999\r");assert(!ui.dirty && ui.draft.bridge_port==2323);
    input("61\r");assert(ui.dirty && ui.draft.bridge_port==1);
    input("665535\r44");assert(ui.draft.startup_mode==START_BRIDGE);
    key('B');assert(!bridge_on);key('S');assert(pn_settings_load(&saved) && saved.bridge_port==65535);
    n=programs;key('B');assert(bridge_on && strstr(output,"Disable TCP"));
    key('V');assert(strstr(output,"192.0.2.42:65535") && strstr(output,"Peer: none"));
    key('B');input("612345\r");key('B');assert(!bridge_on && programs==n);
    key('Q');key('Y');pn_store_init(false);load(&saved);
    assert(saved.startup_mode==START_BRIDGE && saved.bridge_port==65535);
    /* A pre-bridge S1 page has no port extension. */
    uint8_t *old=flash;
    memset(old+118,255,8);old[116]=START_PERRYNET;pn_put16(old+126,pn_crc(old,126));
    pn_store_init(false);load(&saved);assert(saved.bridge_port==2323 && saved.startup_mode==START_PERRYNET);
    test_factory_reset();
    test_bridge_boot_option();
    puts("Factory reset: PASS (confirmation, cancellation, full journal, credential erasure, flash failures, reboot)");
    puts("sysinst/store: PASS (staged edits, masking, cancel/disconnect wipe, ANSI input, bounds, live status, save failures, legacy migration, 256 power-loss boundaries)");
}
