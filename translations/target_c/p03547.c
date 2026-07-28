#include<stdio.h>

int main()
{
    int X,Y;
    scanf("%x%x",&X,&Y);
    if(X<Y)
    printf("<");
    if(X>Y)
    printf(">");
    if(X==Y)
    printf("=");
    return 0;
}
