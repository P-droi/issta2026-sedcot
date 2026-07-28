#include <stdio.h>

int main(void)
{
    int n,k,s=1,i;
    scanf("%d%d",&n,&k);
    for(i=0;i<n;i++){
        if(s*2>s+k)s+=k;
        else s*=2;
    }
    printf("%d",s);
    return 0;
}