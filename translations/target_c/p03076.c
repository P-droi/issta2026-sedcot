#include<stdio.h>
#define min(a,b) ((a)<(b)?(a):(b))

int main(void){
    int d[5];
    register int i;
    for(i = 0;i < 5;i++)scanf("%d",&d[i]);
    int minonedig = 10;
    for(i = 0;i < 5;i++)if(d[i] % 10)minonedig = min(minonedig,d[i] % 10);
    int ans = 0;
    for(i = 0;i < 5;i++)ans += ((d[i] + 9) / 10) * 10;
    ans -= 10 - minonedig;
    printf("%d",ans);
}