#include <stdio.h>

int main()
{
    int n,k,h,i,ans = 0;

    scanf("%d %d",&n,&k);
    for (i = 0; i < n; i++)
    {
        scanf("%d",&h);
        if(h >= k)ans++;
    }

    printf("%d",ans);
}
