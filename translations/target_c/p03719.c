#include <stdio.h>

int main(void)
{
    int a,b,c;
    scanf("%d%d%d",&a,&b,&c);
    puts(c>=a&&b>=c?"Yes":"No");
    return 0;
}