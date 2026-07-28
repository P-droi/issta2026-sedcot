#include <stdio.h>
#include <string.h>
#include <stdlib.h>

int main(void)
{
    int n,l;
    char s[110][110];
    scanf("%d%d", &n, &l);
    for(int i=0;i<n;i++) scanf("%s", s[i]);
    qsort(s,n,sizeof(s[0]),strcmp);
    for(int i=0;i<n;i++) printf("%s",s[i]);
    printf("\n");
    return 0;
}
