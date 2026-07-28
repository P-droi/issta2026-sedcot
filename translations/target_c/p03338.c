#include <stdio.h>
#include <string.h>

int main(void)
{
    int n, k, i, j, max;
    char s[101];
    int h1[26], h2[26];

    scanf("%d%s", &n, s);

    max = 0;
    for (i=1; i<n-1; i++) {
        memset(h1, 0, sizeof(h1));
        memset(h2, 0, sizeof(h2));
        k = 0;

        for (j=0; j<i; j++) h1[s[j]-'a']++;
        for (j=i; j<n; j++) h2[s[j]-'a']++;

        for (j=0; j<26; j++) {
            if (h1[j] && h2[j]) k++;
        }

        if (k>max)  max = k;
    }

    printf("%d\n", max);

    return 0;
}