#include <stdio.h>

int main()
{
    char a[110];
    long long b,i=0;
    scanf("%s",a);
    scanf("%lld",&b);
    while(a[i]==49)i++;
    //printf("%lld",b);
    if(b<=i)printf("1");
    else printf("%d",a[i]-48);
}