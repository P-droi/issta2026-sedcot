#include<stdio.h>
int main(void)
{
    long long int n,i,p=1;
    scanf("%lld",&n);
    for(i=1;i<=n;i++)
        p=(p*i)%1000000007;
    
    printf("%lld\n",p);
    return 0;
}