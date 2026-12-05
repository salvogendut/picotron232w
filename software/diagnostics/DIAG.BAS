10 REM REV D CPC DIAGNOSTIC - LOCOMOTIVE BASIC 1.0/1.1
20 MODE 2:DEFINT A-Z:DP=&FBD0:CP=&FBD1
30 CR$=CHR$(13)+CHR$(10):DIM BA$(7),BC(7)
40 FOR I=0 TO 7:READ BA$(I),BC(I):NEXT:OI=-1
50 DATA 300,10,2400,11,9600,12,19200,13,38400,14,57600,15,115200,16,31250,20
60 GOSUB 500
70 PRINT:PRINT "P = probe/details   L = DB9 loopback   S = raw status   D = port map   Q = quit"
80 INPUT "Test";K$:K$=UPPER$(K$)
90 IF K$="Q" THEN END
100 IF K$="D" THEN GOSUB 500:GOTO 70
110 IF K$="S" THEN PRINT "Status &";HEX$(INP(CP),2);" (01=empty, FF=data OR floating bus)":GOTO 70
120 IF K$="P" THEN GOSUB 1000:GOTO 70
130 IF K$="L" THEN GOSUB 2000:GOTO 70
140 GOTO 70
500 PRINT "PICOTRON/232/W / PICO W - CPC SERIAL DIAGNOSTIC"
510 PRINT "Configured port map (not a detection result):"
520 PRINT "  DATA    &";HEX$(DP,4);" = 64464: IN receives one byte; OUT transmits one byte"
530 PRINT "  CONTROL &";HEX$(CP,4);" = 64465: IN reads status; OUT sends a command"
540 PRINT "  Status: &01 RX empty; &FF RX available. Check status BEFORE reading data."
550 PRINT "  Commands: 1 clear RX, 3 normal mode, 30 baud query, 31 identity (FW 0.3+)"
560 PRINT "  Baud commands: 10=300 11=2400 12=9600 13=19200 14=38400 15=57600"
570 PRINT "                 16=115200 20=31250. Cold default: 115200. Format: 8N1."
580 PRINT "  Partial decode: A5=0, A10=0; A0 selects register. Use these ports only."
590 PRINT "No expansion ROM/RSX is installed. USB status gives faults and Wi-Fi status."
600 PRINT "Bench image: USB 'arm' is required; CPC image requests arm at startup."
610 PRINT "Three Pico flashes alone do NOT confirm CPC bus access."
620 PRINT "P/L select RS232, clear queues and change baud; original baud is restored."
630 PRINT "Disconnect serial traffic. Fit DB9 2-3 loopback only with all power OFF."
640 RETURN
995 OUT CP,32:OUT CP,1:REM SELECT RS232 (OLDER FW ERROR IS CLEARED)
1000 PASS=0:OI=-1:ID$="":PRINT:PRINT "Checking control/status and baud replies..."
1010 OUT CP,3:C=30:GOSUB 3000:IF OK=0 THEN GOTO 1800
1020 FOR I=0 TO 7:IF R$=CR$+"SPEED:"+BA$(I)+CR$ THEN OI=I
1030 NEXT:IF OI<0 THEN PRINT "Invalid initial SPEED reply; NOT RECOGNIZED":GOTO 1800
1040 PRINT "Reported initial baud: ";BA$(OI);" (8N1)"
1050 C=31:GOSUB 3000:IF OK=0 THEN GOTO 1800
1060 IF R$=CR$+"ERROR:COMMAND"+CR$ THEN PRINT "Firmware has no identity command (e.g. 0.2.0).":GOTO 1100
1070 IF LEFT$(R$,11)<>CR$+"REV:D;FW:" OR RIGHT$(R$,22)<>";DATA:FBD0;CTRL:FBD1"+CR$ THEN PRINT "Unexpected identity reply":GOTO 1800
1080 ID$=MID$(R$,3,LEN(R$)-4):PRINT "Board reports: ";ID$
1100 FOR J=2 TO 3
1110 PRINT "Set and read back ";BA$(J);" baud..."
1120 C=BC(J):E$=CR$+"SPEED:"+BA$(J)+CR$:GOSUB 3200:IF OK=0 THEN GOTO 1800
1130 C=30:GOSUB 3200:IF OK=0 THEN GOTO 1800
1140 NEXT
1150 GOSUB 4000:IF OK=0 THEN RETURN
1160 PASS=-1:PRINT "PASS: compatible serial interface RECOGNIZED at &FBD0 / &FBD1."
1170 IF ID$="" THEN PRINT "Profile is PICOTRON/232/W/Pico W; older firmware cannot prove board/version identity."
1180 PRINT "Control path works. Use L to check CPC-to-DB9 transmit AND receive."
1190 RETURN
1800 PRINT "NOT CONFIRMED: absent/disarmed board, port conflict or invalid response."
1810 PRINT "Bench firmware needs USB arm; check status: armed=1 requested=1 fault=0."
1820 IF OI>=0 THEN GOSUB 4000
1830 RETURN
2000 INPUT "DB9 pins 2-3 linked with power OFF, no other serial device? Y/N";K$
2010 IF UPPER$(K$)<>"Y" THEN RETURN
2020 GOSUB 1000:IF PASS=0 THEN RETURN
2030 LP=0:C=12:E$=CR$+"SPEED:9600"+CR$:GOSUB 3200:IF OK=0 THEN GOTO 2400
2040 PRINT "Loopback at 9600: checking all 256 byte values..."
2050 LP=0:OUT CP,1:FOR X=0 TO 255
2060 OUT DP,X:T!=TIME
2070 S=INP(CP):IF S=255 THEN GOTO 2110
2080 IF S<>1 THEN PRINT "Invalid status &";HEX$(S,2):GOTO 2400
2090 IF TIME-T!<600 THEN GOTO 2070
2100 PRINT "RX timeout at byte &";HEX$(X,2):GOTO 2400
2110 B=INP(DP):IF B<>X THEN PRINT "Mismatch: sent &";HEX$(X,2);" received &";HEX$(B,2):GOTO 2400
2120 IF (X MOD 32)=31 THEN PRINT ".";
2130 NEXT:PRINT:T!=TIME
2140 IF INP(CP)<>1 THEN PRINT "Unexpected extra RX data":GOTO 2400
2150 IF TIME-T!<60 THEN GOTO 2140
2160 LP=-1
2400 IF LP=0 THEN PRINT "LOOPBACK FAILED (check link, UART/RS232 path and bus)."
2410 GOSUB 4000:IF OK=0 THEN RETURN
2420 IF LP THEN PRINT "PASS: 256-BYTE DB9 LOOPBACK; CPC bus + UART + RS232 path responded."
2430 PRINT "This is a functional check; it does not measure timing/current margins."
2440 RETURN
3000 REM BOUNDED EXACT REPLY READER; COMMAND C, RESULT R$, SUCCESS OK
3010 OK=0:R$="":OUT CP,1:T!=TIME
3020 IF TIME-T!<30 THEN GOTO 3020
3030 S=INP(CP):IF S<>1 THEN PRINT "No idle response: &";HEX$(S,2):RETURN
3040 OUT CP,C:T!=TIME:Q!=TIME
3050 S=INP(CP)
3060 IF S<>1 AND S<>255 THEN PRINT "Invalid reply status &";HEX$(S,2):RETURN
3070 IF S=255 THEN R$=R$+CHR$(INP(DP)):Q!=TIME
3080 IF LEN(R$)>80 THEN PRINT "Reply too long":RETURN
3090 IF S=1 AND LEN(R$)>2 AND TIME-Q!>=6 THEN GOTO 3140
3100 IF TIME-T!<600 THEN GOTO 3050
3110 PRINT "Reply timeout":RETURN
3140 IF LEFT$(R$,2)<>CR$ OR RIGHT$(R$,2)<>CR$ THEN PRINT "Malformed reply":RETURN
3150 OK=-1:RETURN
3200 GOSUB 3000:IF OK=0 THEN RETURN
3210 IF R$<>E$ THEN OK=0:PRINT "Wrong SPEED acknowledgement/readback"
3220 RETURN
4000 REM RESTORE ORIGINAL BAUD EVEN AFTER A TEST FAILURE
4010 C=BC(OI):E$=CR$+"SPEED:"+BA$(OI)+CR$:GOSUB 3200
4020 IF OK=0 THEN PRINT "WARNING: baud restore FAILED; check USB status before use.":RETURN
4030 C=30:GOSUB 3200
4040 IF OK=0 THEN PRINT "WARNING: restored baud readback FAILED.":RETURN
4050 PRINT "Original baud restored and verified: ";BA$(OI):RETURN
