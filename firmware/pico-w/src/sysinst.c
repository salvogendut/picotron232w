/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "sysinst.h"
#include "version.h"
#include "wipe.h"
#include <stdio.h>
#include <string.h>

enum { MENU,SSID,PASSWORD,PORT,BAUD,QUIT,FORGET,OPEN_NETWORK,STATUS,FACTORY_RESET };
static const uint32_t rates[]={300,2400,9600,19200,31250,38400,57600,115200};
static void write_ui(sysinst *ui,const char *text) { ui->ops->write(text); }
/* Leave column 80 free, especially on the last row where wrapping scrolls. */
enum { FRAME_WIDTH=79, TEXT_WIDTH=FRAME_WIDTH-4, TEXT_COL=3, INPUT_ROW=23 };
static const char status_controls[]="[B] Back to setup    [R] Refresh now    [Q] Quit      Choice: ";
static void cursor(sysinst *ui,unsigned row,unsigned col) {
    char pos[24];snprintf(pos,sizeof pos,"\033[%u;%uH",row,col);write_ui(ui,pos);
}
static void line(sysinst *ui,unsigned row,const char *text) {
    char cells[FRAME_WIDTH+1];
    snprintf(cells,sizeof cells,"| %-*.*s |",TEXT_WIDTH,TEXT_WIDTH,text);
    cursor(ui,row,1);write_ui(ui,cells);
}
static void rule(sysinst *ui,unsigned row,const char *label) {
    char cells[FRAME_WIDTH+1];
    memset(cells,'-',FRAME_WIDTH);
    cells[0]=cells[FRAME_WIDTH-1]='+';cells[FRAME_WIDTH]=0;
    if(*label) {
        size_t n=strlen(label);
        if(n>TEXT_WIDTH-2)n=TEXT_WIDTH-2;
        cells[2]=' ';memcpy(cells+3,label,n);cells[3+n]=' ';
    }
    cursor(ui,row,1);write_ui(ui,cells);
}
static void title(sysinst *ui,const char *text) {
    char cells[FRAME_WIDTH+1];
    snprintf(cells,sizeof cells,"%-*.*s",FRAME_WIDTH,FRAME_WIDTH,text);
    write_ui(ui,"\033[0m\033[2J\033[H\033[7m");write_ui(ui,cells);write_ui(ui,"\033[0m");
}
static void input_line(sysinst *ui,unsigned row,const char *text) {
    line(ui,row,text);
    cursor(ui,row,TEXT_COL+(unsigned)strlen(text));
}
static const char *wifi_state(const sysinst_status *s) {
    return s->connected?"connected":s->link<0?"failed":s->radio?"joining":"off";
}
static const char *mode_name(unsigned mode) {
    if(mode==START_BRIDGE)return "TCP / RS232 bridge";
    return mode==START_PERRYNET?"Wi-Fi / PerryNet":"RS232 / DB9";
}
static void safe_name(char out[33],const char in[33]) {
    size_t i=0;
    while(i<32 && in[i]) {
        unsigned char c=(unsigned char)in[i];out[i]=(c>=32 && c<127)?(char)c:'?';++i;
    }
    out[i]=0;
}
static void status(sysinst *ui) {
    sysinst_status s;ui->ops->status(&s);char text[96];
    if (PICOTRON_RS232_ONLY) {
        snprintf(text,sizeof text,"DB9: %lu baud  8N1  |  CPC bus: %s  fault=%lu",
                 (unsigned long)s.baud,s.armed?"armed":"disarmed",(unsigned long)s.fault);
        line(ui,12,text);
        line(ui,13,s.reset_notice?s.reset_notice:"");
        return;
    }
    snprintf(text,sizeof text,"Wi-Fi: %s  IP: %u.%u.%u.%u  link=%d",wifi_state(&s),
             s.ip[0],s.ip[1],s.ip[2],s.ip[3],s.link);line(ui,12,text);
    snprintf(text,sizeof text,"CPC bus: %s  request=%u  fault=%lu  stream=%s",s.armed?"armed":"disarmed",
             s.wanted,(unsigned long)s.fault,mode_name(s.bridge.enabled?START_BRIDGE:s.wifi));line(ui,13,text);
    line(ui,15,s.bridge.enabled?"[B] Disable TCP / RS232 bridge now":"[B] Enable TCP / RS232 bridge now");
    line(ui,16,s.reset_notice?s.reset_notice:"Bridge mode disarms the CPC bus and reserves DB9 for one TCP client.");
}
static void menu(sysinst *ui,const char *notice) {
    ui->field=MENU;ui->used=0;ui->overflow=false;wipe_bytes(ui->input,sizeof ui->input);
    title(ui,"PICOTRON/232/W " REV_D_VERSION " " REV_D_IMAGE "  |  sysinst setup  (c) salvogendut 2026");
    rule(ui,2,"Startup settings");
    char text[96],name[33];
    if (PICOTRON_RS232_ONLY) {
        for (unsigned row=3;row<=16;++row) line(ui,row,"");
        line(ui,3,"Module: RP2040 Pico / Pico H (RS232 only)");
    } else {
        /* A saved SSID can come from binary PerryNet input: never emit controls. */
        safe_name(name,ui->draft.ssid);
        snprintf(text,sizeof text,"[1] Wi-Fi SSID          %s",name[0]?name:"(not configured)");line(ui,3,text);
        snprintf(text,sizeof text,"[2] Wi-Fi password      %s",ui->draft.password[0]?"[set; hidden]":"[none / open network]");line(ui,4,text);
        snprintf(text,sizeof text,"[3] Auto-connect Wi-Fi  %s",ui->draft.auto_join?"ON":"OFF");line(ui,5,text);
        snprintf(text,sizeof text,"[4] Power-on mode       %s",mode_name(ui->draft.startup_mode));line(ui,6,text);
        snprintf(text,sizeof text,"[6] Bridge TCP port     %u",ui->draft.bridge_port);line(ui,8,text);
        snprintf(text,sizeof text,"[7] Start bridge at boot %s",ui->draft.startup_mode==START_BRIDGE?"ON":"OFF");line(ui,9,text);
        line(ui,10,"[O] Use open network (clear password)    [F] Forget Wi-Fi credentials");
    }
    snprintf(text,sizeof text,"[5] Power-on RS232 baud %lu  (8N1, no flow control)",(unsigned long)ui->draft.serial_baud);line(ui,7,text);
    rule(ui,11,"Live interface");
    line(ui,14,"I/O: &FBD0 data, &FBD1 control/status. A5=0, A10=0; A0 selects.");
    status(ui);
    rule(ui,17,"Actions");
    line(ui,18,PICOTRON_RS232_ONLY?"[S] Save       [R] Reload saved":"[S] Save       [J] Join saved Wi-Fi (closes sessions)    [R] Reload saved");
    line(ui,19,"[V] Status     [D] Factory defaults                      [Q] Quit");
    line(ui,20,ui->dirty?"UNSAVED CHANGES":"Saved settings (or factory defaults if never saved)");
    line(ui,21,notice);
    line(ui,22,"Press a shortcut key. LOCAL ECHO OFF in Minicom (Ctrl+A, E).");
    rule(ui,24,"");
    input_line(ui,INPUT_ROW,"Choice: ");
}
static void refresh_status(sysinst *ui) {
    sysinst_status s;ui->ops->status(&s);
    pn_settings saved;ui->ops->load(&saved);
    char text[96],name[33];
    const char *mode=PICOTRON_RS232_ONLY?(s.wifi?"Local discovery":"RS232 / DB9"):mode_name(s.bridge.enabled?START_BRIDGE:s.wifi);
    snprintf(text,sizeof text,"Current mode : %s",mode);line(ui,3,text);
    snprintf(text,sizeof text,"RS232 baud : %lu  actual=%lu  pending=%lu  8N1, no flow control",
             (unsigned long)s.baud,(unsigned long)s.actual_baud,(unsigned long)s.pending_baud);line(ui,4,text);
    snprintf(text,sizeof text,"CPC bus : %s  request=%u  fault=%lu",s.armed?"armed":"disarmed",s.wanted,(unsigned long)s.fault);line(ui,5,text);
    if(!PICOTRON_RS232_ONLY && s.bridge.enabled) {
        snprintf(text,sizeof text,"TCP %s  %u.%u.%u.%u:%u",s.bridge.listening?"listening on":"waiting for listener",
                 s.ip[0],s.ip[1],s.ip[2],s.ip[3],s.bridge.port);line(ui,6,text);
        if(s.bridge.connected)snprintf(text,sizeof text,"Peer: %u.%u.%u.%u:%u",
                s.bridge.peer[0],s.bridge.peer[1],s.bridge.peer[2],s.bridge.peer[3],s.bridge.peer_port);
        else strcpy(text,"Peer: none");
        line(ui,7,text);
        snprintf(text,sizeof text,"Bytes TCP to DB9: %lu   DB9 to TCP: %lu",
                 (unsigned long)s.bridge.to_serial,(unsigned long)s.bridge.to_tcp);line(ui,8,text);
        snprintf(text,sizeof text,"RX dropped: %lu   UART errors: %lu   TCP errors: %lu",
                 (unsigned long)s.rx_dropped,(unsigned long)s.uart_errors,(unsigned long)s.bridge.net_errors);
        line(ui,9,text);
    }else {
        line(ui,6,"I/O (fixed): &FBD0 data, &FBD1 control/status. A5=0, A10=0; A0 selects.");
        line(ui,7,"");line(ui,8,"");line(ui,9,"");
    }
    if (PICOTRON_RS232_ONLY) {
        for (unsigned row=11;row<=19;++row) if(row!=16) line(ui,row,"");
        line(ui,11,"RP2040 Pico / Pico H (RS232 only)");
        snprintf(text,sizeof text,"Saved power-on: RS232 / DB9, %lu baud",(unsigned long)saved.serial_baud);
        line(ui,17,text);
    } else {
        snprintf(text,sizeof text,"Wi-Fi : %s  radio=%s  link=%d   IPv4: %u.%u.%u.%u",wifi_state(&s),
                 s.radio?"on":"off",s.link,s.ip[0],s.ip[1],s.ip[2],s.ip[3]);line(ui,11,text);
        safe_name(name,s.ssid);
        snprintf(text,sizeof text,"%s : %s",s.connected?"Connected AP (SSID)":"Join target (SSID)",name[0]?name:"(none)");line(ui,12,text);
        if(s.connected && s.bssid_valid) {
            char signal[20];
            if(s.rssi<0)snprintf(signal,sizeof signal,"%ld dBm",(long)s.rssi);
            else strcpy(signal,"unavailable");
            snprintf(text,sizeof text,"Signal: %s   AP BSSID: %02X:%02X:%02X:%02X:%02X:%02X",signal,
                     s.bssid[0],s.bssid[1],s.bssid[2],s.bssid[3],s.bssid[4],s.bssid[5]);
        }else snprintf(text,sizeof text,"Signal / AP BSSID: unavailable");
        line(ui,13,text);
        snprintf(text,sizeof text,"Netmask: %u.%u.%u.%u   Gateway: %u.%u.%u.%u",s.mask[0],s.mask[1],s.mask[2],s.mask[3],
                 s.gateway[0],s.gateway[1],s.gateway[2],s.gateway[3]);line(ui,14,text);
        char mac[32]="unavailable (radio off)";
        if(s.radio)snprintf(mac,sizeof mac,"%02X:%02X:%02X:%02X:%02X:%02X",s.mac[0],s.mac[1],s.mac[2],s.mac[3],s.mac[4],s.mac[5]);
        snprintf(text,sizeof text,"DNS: %u.%u.%u.%u   Pico Wi-Fi MAC: %s",s.dns[0],s.dns[1],s.dns[2],s.dns[3],mac);
        line(ui,15,text);
        snprintf(text,sizeof text,"Saved power-on: %s, RS232 %lu baud, TCP port %u",mode_name(saved.startup_mode),
                 (unsigned long)saved.serial_baud,saved.bridge_port);line(ui,17,text);
        safe_name(name,saved.ssid);
        snprintf(text,sizeof text,"Saved Wi-Fi SSID: %s",name[0]?name:"(none)");line(ui,18,text);
        snprintf(text,sizeof text,"Saved auto-connect: %s   Saved password: %s",saved.auto_join?"ON":"OFF",saved.password[0]?"[set; hidden]":"[none / open]");line(ui,19,text);
    }
    line(ui,20,ui->dirty?"Setup has UNSAVED changes; they are not shown as saved configuration.":"");
    line(ui,21,s.reset_notice?s.reset_notice:"");
    wipe_bytes(&saved,sizeof saved);
}
void sysinst_show_status(sysinst *ui) {
    if(!ui->active)return;
    ui->field=STATUS;
    title(ui,"PICOTRON/232/W " REV_D_VERSION " " REV_D_IMAGE "  |  Status (live, read-only)");
    rule(ui,2,"Live interface");rule(ui,10,PICOTRON_RS232_ONLY?"Module":"Wi-Fi network / DHCP");rule(ui,16,"Saved startup");
    rule(ui,22,"Controls");
    rule(ui,24,"");
    refresh_status(ui);
    input_line(ui,INPUT_ROW,status_controls);
}
void sysinst_open(sysinst *ui,const sysinst_ops *ops) {
    wipe_bytes(ui,sizeof *ui);ui->ops=ops;ui->active=true;
    ops->load(&ui->draft);menu(ui,PICOTRON_RS232_ONLY?"Press S to save the power-on baud rate.":"Save startup settings with S. J joins the saved network immediately.");
}
void sysinst_close(sysinst *ui) {
    if(ui->active)write_ui(ui,"\033[0m\033[2J\033[HSetup closed. Type help for USB commands.\r\n");
    wipe_bytes(ui,sizeof *ui);
}
void sysinst_poll(sysinst *ui,uint32_t now_ms) {
    if(!ui->active || (ui->field!=MENU && ui->field!=STATUS) || (uint32_t)(now_ms-ui->refreshed)<1000)return;
    ui->refreshed=now_ms;
    if(ui->field==STATUS) {
        refresh_status(ui);
        cursor(ui,INPUT_ROW,TEXT_COL+sizeof status_controls-1);
    }else {
        status(ui);
        cursor(ui,INPUT_ROW,TEXT_COL+sizeof "Choice: "-1);
    }
}
static void prompt(sysinst *ui,unsigned field,const char *text) {
    ui->field=field;ui->used=0;ui->overflow=false;wipe_bytes(ui->input,sizeof ui->input);
    bool entry=field==SSID || field==PASSWORD || field==PORT;
    line(ui,20,field==BAUD?"1:300  2:2400  3:9600  4:19200  5:31250  6:38400  7:57600  8:115200":"");
    line(ui,21,entry?"Leave blank to keep the value. Ctrl+C cancels. Ctrl+U clears input.":
                    "Select a key. Ctrl+C cancels.");
    line(ui,22,entry?text:"");
    input_line(ui,INPUT_ROW,entry?"> ":text);
}
static void finish_field(sysinst *ui) {
    ui->input[ui->used]=0;
    if(ui->overflow) {menu(ui,"Input too long or contains unsupported bytes; nothing changed.");return;}
    if(!ui->used) {menu(ui,"Field unchanged.");return;}
    if(ui->field==PORT) {
        unsigned port=0;
        for(unsigned i=0;i<ui->used;++i) {
            char c=ui->input[i];
            if(c<'0' || c>'9') {port=0;break;}
            port=port*10u+(unsigned)(c-'0');
        }
        if(!port || port>65535) {menu(ui,"Enter a TCP port from 1 to 65535.");return;}
        ui->dirty|=ui->draft.bridge_port!=port;ui->draft.bridge_port=(uint16_t)port;
        menu(ui,"Port staged. Save, then enable the bridge to use this port.");return;
    }
    if(ui->field==PASSWORD && ui->used<8) {menu(ui,"WPA2 password must be 8-63 characters; use O for an open network.");return;}
    char *dest=ui->field==SSID?ui->draft.ssid:ui->draft.password;
    size_t cap=ui->field==SSID?sizeof ui->draft.ssid:sizeof ui->draft.password;
    if(strcmp(dest,ui->input)) {wipe_bytes(dest,cap);memcpy(dest,ui->input,ui->used);ui->dirty=true;}
    menu(ui,"Field updated in draft. S saves; J then joins Wi-Fi.");
}
void sysinst_input(sysinst *ui,int c) {
    if(!ui->active)return;
    if(c=='\n' && ui->skip_lf) {ui->skip_lf=false;return;}
    ui->skip_lf=c=='\r';
    /* Ignore ANSI cursor/function sequences; their trailing letters must not
       become menu commands. Ctrl+C is the explicit field cancellation key. */
    if(ui->escape) {
        if(ui->escape==1)ui->escape=(c=='[' || c=='O')?2:0;
        else if(c>=0x40 && c<=0x7e)ui->escape=0;
        return;
    }
    if(c==27) {ui->escape=1;return;}
    if(c==3) {
        if(ui->field!=MENU && ui->field!=STATUS)menu(ui,"Cancelled; draft retained.");
        else if(ui->dirty)prompt(ui,QUIT,"Discard unsaved changes and quit? Y/N: ");
        else sysinst_close(ui);
        return;
    }
    if(ui->field==SSID || ui->field==PASSWORD || ui->field==PORT) {
        if(c=='\r' || c=='\n') {finish_field(ui);return;}
        if(c==8 || c==127) {
            if(ui->used) {ui->input[--ui->used]=0;write_ui(ui,"\b \b");}
        }else if(c==21) {
            while(ui->used) {ui->input[--ui->used]=0;write_ui(ui,"\b \b");}
            ui->overflow=false;
        }else if(c>=32 && c<127) {
            size_t max=ui->field==PORT?5:ui->field==SSID?32:63;
            if(ui->used==max) {ui->overflow=true;return;}
            ui->input[ui->used++]=(char)c;
            char echo[2]={ui->field==PASSWORD?'*':(char)c,0};write_ui(ui,echo);
        }else if(c>=128)ui->overflow=true;
        return;
    }
    if(c>='a' && c<='z')c-='a'-'A';
    if(ui->field==FACTORY_RESET) {
        if(c=='Y') {
            void (*reset)(void)=ui->ops->factory_reset;
            write_ui(ui,"\r\nRestarting the Pico to restore factory defaults.\r\n");
            wipe_bytes(ui,sizeof *ui);
            reset();
        }else if(c=='N' || c=='\r' || c=='\n')menu(ui,"Factory reset cancelled; draft retained.");
        return;
    }
    if(c=='\r' || c=='\n')return;
    if(ui->field==STATUS) {
        if(c=='B')menu(ui,"");
        else if(c=='R' || c==12)sysinst_show_status(ui);
        else if(c=='Q') {if(ui->dirty)prompt(ui,QUIT,"Discard unsaved changes and quit? Y/N: ");else sysinst_close(ui);}
        return;
    }
    if(ui->field==QUIT || ui->field==FORGET || ui->field==OPEN_NETWORK) {
        if(c=='Y') {
            if(ui->field==QUIT) {sysinst_close(ui);return;}
            if(ui->field==FORGET)wipe_bytes(ui->draft.ssid,sizeof ui->draft.ssid);
            wipe_bytes(ui->draft.password,sizeof ui->draft.password);ui->dirty=true;
            menu(ui,"Credentials changed in draft. S saves; current connection is unchanged.");
        }else if(c=='N')menu(ui,"Cancelled; draft retained.");
        return;
    }
    if(ui->field==BAUD) {
        if(c>='1' && c<='8') {
            uint32_t baud=rates[c-'1'];ui->dirty|=ui->draft.serial_baud!=baud;
            ui->draft.serial_baud=baud;menu(ui,"Baud changed in draft; applies at next Pico power-on.");
        }
        return;
    }
    switch(c) {
    case 'V':sysinst_show_status(ui);break;
    case '5':prompt(ui,BAUD,"Rate [1-8]: ");break;
#if PICOTRON_RS232_ONLY
    case '1':case '2':case '3':case '4':case '6':case '7':
    case 'B':case 'O':case 'F':case 'J':
        menu(ui,"Wi-Fi and TCP bridging are unavailable on this Pico.");break;
#else
    case '1':prompt(ui,SSID,"New SSID (1-32 printable characters): ");break;
    case '2':prompt(ui,PASSWORD,"New password (hidden, 8-63 characters): ");break;
    case '3':ui->draft.auto_join=!ui->draft.auto_join;ui->dirty=true;menu(ui,"Auto-connect changed in draft.");break;
    case '4':ui->draft.startup_mode=(ui->draft.startup_mode+1)%3;ui->dirty=true;menu(ui,"Power-on mode changed in draft.");break;
    case '6':prompt(ui,PORT,"New bridge listening port (1-65535): ");break;
    case '7':
        ui->draft.startup_mode=ui->draft.startup_mode==START_BRIDGE?START_RS232:START_BRIDGE;
        ui->dirty=true;
        menu(ui,ui->draft.startup_mode==START_BRIDGE?
             "Press S to save. For Wi-Fi at boot, set credentials and turn [3] ON.":
             "Boot mode set to RS232. Use [4] for PerryNet. Press S to save.");
        break;
    case 'B': {
        sysinst_status s;ui->ops->status(&s);
        if(!s.bridge.enabled && ui->dirty) {menu(ui,"Save or reload the draft before enabling the bridge.");break;}
        if(!ui->ops->set_bridge(!s.bridge.enabled))menu(ui,"Bridge unavailable. Check Status for a firmware fault.");
        else menu(ui,s.bridge.enabled?"Bridge disabled. DB9 is in RS232 mode. The CPC bus is disarmed.":
                  "Bridge enabled. V shows the active IP, port and client.");
        break;
    }
    case 'O':prompt(ui,OPEN_NETWORK,"Clear password for an OPEN network? Y/N: ");break;
    case 'F':prompt(ui,FORGET,"Forget saved Wi-Fi credentials on next Save? Y/N: ");break;
    case 'J': {
        if(ui->dirty) {menu(ui,"Save or reload the draft before joining Wi-Fi.");break;}
        uint8_t result=ui->ops->join(&ui->draft);
        menu(ui,result==PN_OK?"Joining saved Wi-Fi; allow up to 30 seconds for association and DHCP.":
             result==PN_BAD_ARGUMENT?"No saved SSID. Set SSID and password, then Save.":
             "Wi-Fi join failed or firmware fault active. Check USB status.");break;
    }
#endif
    case 'D':prompt(ui,FACTORY_RESET,PICOTRON_RS232_ONLY?"Reset RS232 settings and reboot? Y/N [N]: ":"Clear Wi-Fi credentials and settings, discard edits and reboot? Y/N [N]: ");break;
    case 'R':ui->ops->load(&ui->draft);ui->dirty=false;menu(ui,"Reloaded saved settings; discarded draft edits.");break;
    case 'S': {
        if(!ui->dirty) {menu(ui,"No changes to save.");break;}
        uint8_t result=ui->ops->save(&ui->draft);
        if(result==PN_OK) {ui->dirty=false;menu(ui,PICOTRON_RS232_ONLY?"Saved and verified. The baud rate applies at next power-on.":"Saved and verified. J joins now; startup settings need a Pico restart.");}
        else menu(ui,result==PN_BUSY?"Save area full: restart Pico, then retry. Draft has NOT been saved.":
                  "Save failed. Draft retained; retry Save before restarting the Pico.");
        break;
    }
    case 'Q':if(ui->dirty)prompt(ui,QUIT,"Discard unsaved changes and quit? Y/N: ");else sysinst_close(ui);break;
    case 12:menu(ui,"");break; /* Ctrl+L redraw */
    default:break;
    }
}
