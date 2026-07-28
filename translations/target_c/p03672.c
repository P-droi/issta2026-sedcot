#include <stdio.h>
#include <string.h>

int main(void)
{
    char s[201];
    int n,i;
    scanf("%s",s);
    n=strlen(s)-1;
    do{
        s[n]='\0';
        n--;
        if(strlen(s)%2)continue;
        for(i=0;i<strlen(s)/2;i++)if(s[i]!=s[strlen(s)/2+i])break;
        if(i==strlen(s)/2)break;
    }while(1);
    printf("%d",strlen(s));
    return 0;
}