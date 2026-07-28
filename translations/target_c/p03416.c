#include <stdio.h>

int main(void)
{
    int a,b,s=0,i;
    scanf("%d%d",&a,&b);
    for(i=a;i<=b;i++)if(i/10000%10==i%10&&i/1000%10==i/10%10)s++;
    printf("%d",s);
    return 0;
}