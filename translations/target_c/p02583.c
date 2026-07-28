#include<stdio.h>
#define max(lhs,rhs) ((lhs)>(rhs)?(lhs):(rhs))

int main(void){
    register int i,j,k;
    int n,ans = 0;
    scanf("%d",&n);
    if(n < 3){
        puts("0");
        return 0;
    }
    long l[n];
    for(i = 0;i < n;i++)scanf("%ld",&l[i]);
    for(i = 0;i < n;i++)for(j = i+1;j < n;j++)for(k = j + 1;k < n;k++)if(l[i] != l[j] && l[j] != l[k] && l[i] != l[k] && (l[i]+l[j]+l[k] - max(l[i],max(l[j],l[k]))*2 > 0))
        ans++;
    printf("%d",ans);
}