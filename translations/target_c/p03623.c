#include <stdio.h>
#include <stdlib.h>

int main(void)
{
    int x,a,b;
    scanf("%d%d%d",&x,&a,&b);
    puts(abs(x-a)>abs(x-b)?"B":"A");
    return 0;
}