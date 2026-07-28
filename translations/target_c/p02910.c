#include <stdio.h>
#include <stdlib.h>

int main(void){
    int x=0;
    char s[101];
    scanf("%s",s);
    for(int i=0; s[i]!=NULL; i++){
        if(i%2==0 && s[i]=='L' || i%2==1 && s[i]=='R')
            x++;
    }
    if(x==0)
        printf("Yes");
    else
        printf("No");
}
