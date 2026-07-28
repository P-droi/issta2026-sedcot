#include <stdio.h>
#include <string.h>

int main() {
    char s[100001];
    scanf("%s",s);
    int ans=0,m='a';
    for(int i = 0;i<26;i++) {
        if (strchr(s, m) == NULL) {
            printf("%c",m);
            return 0;
        } else {
            m++;
        }
    }
    printf("None");
    return 0;
}