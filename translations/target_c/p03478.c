#include<stdio.h>
int a,b;
int sum(int f)
{
    int m,n,g=0;
    while(f>0)
    {
        g=g+f%10;
        f/=10;
    }
    return g;
}
int main()
{
    int c,d,i,j=0,m,n;
    scanf("%d%d%d",&c,&m,&n);
    for(i=1;i<=c;i++)
    {
        d=sum(i);
        if(d>=m&&d<=n)j+=i;
    }
    printf("%d\n",j);
    return 0;

}
