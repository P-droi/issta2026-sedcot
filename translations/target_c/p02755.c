#include <stdio.h>

int main()
{
    int a,b;
    scanf("%d %d",&a,&b);

    int i;
    for (i = 0; i <= 1000; i++)
    {
        if(i * 8 / 100 == a && i / 10 == b)break;
    }
    
    if(i == 1001)printf("-1");
    else printf("%d",i);
}
