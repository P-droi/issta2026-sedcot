#include <stdio.h>

int main(void)
{
    int n,k,x,s=0,i;
    scanf("%d%d",&n,&k);
    for(i=0;i<n;i++){
        scanf("%d",&x);
        if(x*2>(k-x)*2)s+=(k-x)*2;
        else s+=x*2;
    }
    printf("%d",s);
    return 0;
}