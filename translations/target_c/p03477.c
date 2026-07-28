#include<stdio.h>
int main()
{
    int a,b,c,d;
    scanf("%d%d%d%d",&a,&b,&c,&d);
    if(a+b>c+d) printf("Left\n");
    if(a+b<c+d) printf("Right\n");
    if(a+b==c+d) printf("Balanced\n");
    return 0;
}

