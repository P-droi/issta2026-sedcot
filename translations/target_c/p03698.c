#include <stdio.h>
#include <string.h>

int main() {
    char s[27],ans[4]="yes";
    scanf("%s",s);
    for(int i=0;i<strlen(s);i++){
        for(int m=1;m<strlen(s)-i;m++){
            strcpy(ans,s[i]==s[i+m]?"no":ans);
        }
    }
    printf("%s\n",ans);
    return 0;
}