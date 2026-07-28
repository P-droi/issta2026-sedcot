#include <stdio.h>

int main(void)
{
    int n,a[100],i,t=1,s=0;
    scanf("%d",&n);
    for(i=0;i<n;i++)scanf("%d",&a[i]);
    for(i=1;i<n;i++){
        if(a[i-1]!=a[i]){
            s+=t/2;
            t=0;
        }
        t++;
    }
    s+=t/2;
    printf("%d",s);
    return 0;
}