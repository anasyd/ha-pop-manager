#include "cactus.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int main(void) {
    static int16_t samples[480000];
    static float pcm[480000];
    static char hints[8193],result[65536];
    uint32_t len;
    if (fread(&len,4,1,stdin)!=1 || len>8192 ||
        fread(hints,1,len,stdin)!=len) return 1;
    size_t n=fread(samples,2,480000,stdin);
    if(!n || ferror(stdin) || fgetc(stdin)!=EOF) return 2;
    for(size_t i=0;i<n;i++) pcm[i]=samples[i]/32768.0f;
    FILE *f=fopen("whistle.cact","rb");
    if(!f || fseek(f,0,SEEK_END)) return 3;
    long size=ftell(f);
    if(size<=0 || size>32000000) return 4;
    rewind(f);
    void *buf=malloc(size);
    if(!buf || fread(buf,1,size,f)!=(size_t)size) return 5;
    fclose(f);
    int rc=cactus_load(buf,size);
    free(buf);
    if(rc<0 || cactus_transcribe(pcm,n,"en",hints,0,result,sizeof(result))<0) return 6;
    puts(result);
    return 0;
}
