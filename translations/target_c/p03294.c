#include<stdio.h>
int main()
{
    int a,sum=0,n,i;
    scanf("%d",&n);
    for(i=1;i<=n;i++)
    {
        scanf("%d",&a);
        sum=sum+a-1;
    }
    printf("%d\n",sum);
    return 0;
    
}