#include <stdio.h>

int main(void)
{
    int a,b,x;
    scanf("%d%d%d",&a,&b,&x);
    puts(a+b>=x&&x>=a?"YES":"NO");
    return 0;
}