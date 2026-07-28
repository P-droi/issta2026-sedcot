#include <stdio.h>
#include <math.h>

int main(void){
    int a,b,c,d;
    scanf("%d%d%d%d",&a,&b,&c,&d);
    if(abs(a-c)<=d)printf("Yes\n");
    else if(abs(a-b)<=d && abs(b-c)<=d)printf("Yes\n");
    else printf("No\n");
    return 0;
}