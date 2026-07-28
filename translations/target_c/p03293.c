#include <stdio.h>
#include <string.h>

int main(void)
{
    char s[201],t[101],a[101];
    scanf("%s%s",s,t);
    strcpy(a,s);
    strcat(s,a);
    if(strstr(s,t)!=NULL)puts("Yes");
    else puts("No");
    return 0;
}