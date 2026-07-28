#include <stdio.h>
int main(void){
    char S[100001];
    scanf("%s",S);
    int i=0,ok=0,bad=0;
    while(S[i]!='\0'){
        if((S[i]-'0')%2 == i%2) ok++;
        else bad++;
        i++;
    }
    
    if(ok>bad) printf("%d",bad);
    else printf("%d",ok);

    return 0;
}