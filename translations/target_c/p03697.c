#include <stdio.h>

int main(void)
{
    int a,b;
    scanf("%d%d",&a,&b);
    if(10>a+b)printf("%d",a+b);
    else puts("error");
    return 0;
}