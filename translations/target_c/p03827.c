#include <stdio.h>

int main(void)
{
    char s[101];
    int n,x=0,a=0,i;
    scanf("%d%s",&n,s);
    for(i=0;i<n;i++){
        if(s[i]=='I')x++;
        else x--;
        if(x>a)a=x;
    }
    printf("%d",a);
    return 0;
}