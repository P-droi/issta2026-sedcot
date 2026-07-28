#include <stdio.h>
#include <string.h>
int main(void){
    char s[10+5];
    scanf("%s", s);
    int max=0, l=0;
    for(int i=0; i<strlen(s); i++){
        if(s[i]=='A' || s[i]=='C' || s[i]=='G' || s[i]=='T'){
            l++;
        }else{
            l=0;
        }
        if(max<l)max=l;
    }
    
    printf("%d\n", max);
    return 0;
}
