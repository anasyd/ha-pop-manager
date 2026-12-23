#include "cactus.h"
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>

static int load(void) {
    FILE *f=fopen("needle3.cact","rb");
    if(!f || fseek(f,0,SEEK_END)) return -1;
    long n=ftell(f);
    if(n<=0 || n>67108864 || fseek(f,0,SEEK_SET)) return -1;
    unsigned char *data=malloc(n);
    if(!data || fread(data,1,n,f)!=(size_t)n) return -1;
    fclose(f);
    int rc=cactus_load(data,n);
    free(data);
    return rc;
}

static char *field(size_t limit) {
    uint32_t n;
    if(fread(&n,sizeof(n),1,stdin)!=1 || !n || n>limit) return NULL;
    char *buf=calloc(n+1,1);
    if(!buf || fread(buf,1,n,stdin)!=n || memchr(buf,0,n)) { free(buf); return NULL; }
    return buf;
}
int main(void){
    cactus_set_threads(2);
    if(load()<0) return 1;
    puts("READY"); fflush(stdout);
    static char out[65536], last_date[129], last_tools[32769];
    for(;;) {
        char *date=field(128);
        if(!date) return 0;
        alarm(25);
        char *tools=field(32768), *input=field(8192);
        if(!tools || !input) return 2;
        if(strcmp(date,last_date) || strcmp(tools,last_tools)) {
            if(cactus_init(date,tools,NULL)<0) return 3;
            strcpy(last_date,date);
            strcpy(last_tools,tools);
        }
        cactus_reset();
        memset(out,0,sizeof(out));
        int rc=cactus_complete(input,NULL,0,192,out,sizeof(out)-1);
        if(rc<0 || !out[0]) return 4;
        uint32_t n=strlen(out);
        if(fwrite(&n,sizeof(n),1,stdout)!=1 || fwrite(out,1,n,stdout)!=n || fflush(stdout)) return 5;
        alarm(0);
        free(date);free(input);free(tools);
    }
}
