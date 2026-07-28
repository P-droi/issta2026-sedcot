#include <stdio.h>

int main(void)
{
    char c[100][101];
    int h,w,i,j;
    scanf("%d%d",&h,&w);
    for(i=0;i<h;i++)scanf("%s",c[i]);
    for(i=0;i<h;i++)for(j=0;j<2;j++)puts(c[i]);
    return 0;
}