#include <stdio.h>
#include <string.h>

int main(void)
{
    char a[100][101],b[100][101];
    int h,w,t,i,j;
    scanf("%d%d",&h,&w);
    for(i=0;i<h;i++)scanf("%s",a[i]);
    for(i=0;i<h;i++)strcpy(b[i],a[i]);
    for(i=0;i<h;i++){
        t=0;
        for(j=0;j<w;j++)if(a[i][j]=='#')t=1;
        if(1>t)for(j=0;j<w;j++)b[i][j]='0';
    }
    for(i=0;i<w;i++){
        t=0;
        for(j=0;j<h;j++)if(a[j][i]=='#')t=1;
        if(t==0)for(j=0;j<h;j++)b[j][i]='0';
    }
    for(i=0;i<h;i++){
        t=0;
        for(j=0;j<w;j++){
            if(b[i][j]=='0')continue;
            else if(a[i][j]=='#')t=1;
            printf("%c",a[i][j]);
        }
        if(t>0)puts("");
    }
    return 0;
}