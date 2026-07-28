#include<stdio.h>
int main(){
    char s[1000];
    scanf("%s",s);
    for(int i=0;s[i]!='\0';i++)s[i]='x';
    printf("%s",s);
    return 0;
    
}