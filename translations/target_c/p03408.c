#include <stdio.h>
#include <string.h>

int main(void)
{
    char s[100][11],t[100][11];
    int n,m,a=0,i,j,k;
    scanf("%d",&n);
    for(i=0;i<n;i++)scanf("%s",s[i]);
    scanf("%d",&m);
    for(i=0;i<m;i++)scanf("%s",t[i]);
    for(i=0;i<n;i++){
        k=0;
        for(j=0;j<n;j++)if(strcmp(s[i],s[j])==0)k++;
        for(j=0;j<m;j++)if(strcmp(s[i],t[j])==0)k--;
        if(k>a)a=k;
    }
    printf("%d",a);
}