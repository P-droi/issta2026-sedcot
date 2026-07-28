#include <stdio.h>

int main(void)
{
    int a,b,k,i,m;
    scanf("%d%d%d",&a,&b,&k);
    m=a+k-1;
    for(i=a;i<a+k;i++)if(b>=i)printf("%d\n",i);
    for(i=b-k+1;i<=b;i++)if(i>m&&i>=a)printf("%d\n",i);
    return 0;
}