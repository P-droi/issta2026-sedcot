#include<stdio.h>
int main()
{
    int n,a,b;
    scanf("%d",&n);
    a=(n/500)*1000;
    b=((n%500)/5)*5;
    printf("%d",a+b);

    return 0;
}