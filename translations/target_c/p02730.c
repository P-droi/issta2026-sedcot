#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(){
    char s[99];
    scanf("%s",s);
    int n = strlen(s);
    for(int i = 0;i < n / 2;i++){
        if(s[i] == s[n - i - 1] && s[i] == s[((n - 1) / 2) - i - 1] && s[n - i - 1] == s[((n + 3) / 2) + i - 1]) continue;
        printf("No");
        return 0;
    }
    printf("Yes");
    return 0;
}
