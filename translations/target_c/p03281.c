#include <stdio.h>

int main()
{
    int a,b=0;
    scanf("%d",&a);
    if(a>=105)b++;
    if(a>=135)b++;
    if(a>=165)b++;
    if(a>=189)b++;
    if(a>=195)b++;
    printf("%d",b);
}