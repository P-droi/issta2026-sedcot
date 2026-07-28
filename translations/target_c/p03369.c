#include <stdio.h>

int main(void)
{
    char s[4];
    int n=700,i;
    scanf("%s",s);
    for(i=0;i<3;i++)if(s[i]=='o')n+=100;
    printf("%d",n);
    return 0;
}