/* SPDX-License-Identifier: GPL-3.0-or-later
   Append-only settings journal. Erasure occurs ONLY before the bus starts.
   A protected sector always retains the previous valid record on power loss. */
#include "pn_store.h"
#include "version.h"
#include <string.h>
static pn_settings saved;
static bool valid,available;
static uint32_t sequence;
static unsigned cursor,limit;
static bool record(const uint8_t *p,pn_settings *out,uint32_t *seq) {
    if(memcmp(p,"PND4",4) || pn_u16(p+126)!=pn_crc(p,126) ||
       !memchr(p+12,0,33) || !memchr(p+45,0,65))return false;
    pn_settings_defaults(out);
    /* 0.4.x left this extension erased. Keep its credentials and defaults. */
    if(p[110]!=0xff || p[111]!=0xff) {
        if(memcmp(p+110,"S1",2) || !pn_serial_baud_supported(pn_u32(p+112)) ||
           p[116]>1 || p[117]>1)return false;
        out->serial_baud=pn_u32(p+112);out->startup_mode=p[116];out->auto_join=p[117]!=0;
        if(p[118]!=0xff || p[119]!=0xff) {
            if(memcmp(p+118,"B1",2) || !pn_u16(p+120) || p[122]>1)return false;
            out->bridge_port=pn_u16(p+120);
            if(p[122])out->startup_mode=START_BRIDGE;
        }
    }
    *seq=pn_u32(p+4);out->baud=pn_u32(p+8);
    memcpy(out->ssid,p+12,33);memcpy(out->password,p+45,65);return true;
}
static bool prepare_sector(unsigned offset) {
    cursor=offset;limit=offset+PN_STORE_SECTOR;
    available=pn_store_erase(offset);
    if(!available)return false;
    const uint8_t *sector=pn_store_flash()+offset;
    for(unsigned i=0;i<PN_STORE_SECTOR;++i) {
        if(sector[i]!=0xff) {available=false;return false;}
    }
    return true;
}
bool pn_store_init(bool factory_reset) {
    const uint8_t *flash=pn_store_flash();
    valid=available=false;sequence=0;unsigned latest=0;
    if(!flash)return false;
    for(unsigned offset=0;offset<2*PN_STORE_SECTOR;offset+=PN_STORE_PAGE) {
        pn_settings candidate;uint32_t seq;
        if(record(flash+offset,&candidate,&seq) && (!valid || (int32_t)(seq-sequence)>0)) {
            saved=candidate;sequence=seq;latest=offset;valid=true;
        }
    }
    unsigned spare=valid && latest<PN_STORE_SECTOR ? PN_STORE_SECTOR : 0;
    if(!prepare_sector(spare))return false;
    if(!factory_reset)return true;
    /* Commit and verify defaults before erasing the sector with the latest
       settings. A power cut always leaves a complete record to boot from. */
    pn_settings defaults;
    pn_settings_defaults(&defaults);
    if (PICOTRON_RS232_ONLY && valid) {
        /* Only the serial setting belongs to this module. Keep the W profile
           intact across an RS232 factory reset and a later firmware swap. */
        uint32_t factory_baud=defaults.serial_baud;
        defaults=saved;
        defaults.serial_baud=factory_baud;
    }
    if(pn_settings_save(&defaults)!=PN_OK)return false;
    return prepare_sector(PN_STORE_SECTOR-spare);
}
bool pn_settings_load(pn_settings *out) { if(valid)*out=saved;return valid; }
uint8_t pn_settings_save(const pn_settings *settings) {
    if(!memchr(settings->ssid,0,sizeof settings->ssid) ||
       !memchr(settings->password,0,sizeof settings->password) ||
       !pn_serial_baud_supported(settings->serial_baud) || settings->startup_mode>START_BRIDGE ||
       !settings->bridge_port)return PN_BAD_ARGUMENT;
    if(!available)return PN_IO_ERROR;
    if(cursor>=limit)return PN_BUSY;
    uint8_t page[PN_STORE_PAGE];memset(page,0xff,sizeof page);
    memcpy(page,"PND4",4);pn_put32(page+4,sequence+1);pn_put32(page+8,settings->baud);
    memcpy(page+12,settings->ssid,33);memcpy(page+45,settings->password,65);
    memcpy(page+110,"S1",2);pn_put32(page+112,settings->serial_baud);
    /* Earlier S1 readers retain the credentials and fall back to ordinary RS232. */
    page[116]=settings->startup_mode==START_PERRYNET;page[117]=settings->auto_join;
    memcpy(page+118,"B1",2);pn_put16(page+120,settings->bridge_port);
    page[122]=settings->startup_mode==START_BRIDGE;
    pn_put16(page+126,pn_crc(page,126));
    unsigned at=cursor;cursor+=PN_STORE_PAGE; /* never retry a partly programmed page */
    if(!pn_store_program(at,page))return PN_IO_ERROR;
    pn_settings checked;uint32_t seq;
    if(!record(pn_store_flash()+at,&checked,&seq) || memcmp(page,pn_store_flash()+at,sizeof page))return PN_IO_ERROR;
    saved=checked;sequence=seq;valid=true;return PN_OK;
}
