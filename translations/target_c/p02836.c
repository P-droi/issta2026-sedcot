#include <stdio.h>
#include <string.h>

char s[110];
 
int main() {
    scanf("%s", s);
    int n = strlen(s);
    int ans = 0;
    for (int i = 0; i < n / 2; i++) {
        if (s[i] != s[n - 1 - i]) ans++;
    }
    printf("%d\n", ans);
}