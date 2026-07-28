#include <stdio.h>

int main(void){
    int a,b,c;
    int count=1;
    scanf("%d%d%d",&a,&b,&c);
    if(a!=b)count++;
    if(a!=c && b!=c)count++;
    printf("%d",count);
    return 0;
}