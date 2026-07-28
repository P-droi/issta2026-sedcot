
#include<stdio.h>
int main()
{
    int p,q,r,min;
    scanf("%d%d%d",&p,&q,&r);
    min=((p+q)>(q+r)?((q+r)>(p+r)?(p+r):(q+r)):((p+q)>(p+r)?(p+r):(p+q)));
    printf("%d",min);
    return 0;
}
