#include<stdio.h>

int main(void){
    int r,l,d;
    scanf("%d%d%d",&l,&r,&d);
    int ans = 0;
    for(;l <= r;l++)if(!(l % d))ans++;
    printf("%d",ans);
}