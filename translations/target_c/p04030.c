#include <stdio.h>

int main(void){
    char s[11], t[11];
    int i,j=0;
    scanf("%s",s);
    for(i=0; s[i] != '\0'; i++){
        if(s[i] != 'B'){
            t[j] = s[i];
            j++;
        }else if(j>=1){
            t[j-1] = ' ';
            j--;
        }
    }
    t[j]='\0';
    printf("%s\n",t);
    return 0;
}
