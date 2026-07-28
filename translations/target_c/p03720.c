#include <stdio.h>

int main(void){
    int n, m, a[51], b[51], count[51]={0};
    scanf("%d%d", &n, &m);
    for(int i=0; i<m; i++) scanf("%d%d", &a[i], &b[i]);
    for(int i=0; i<m; i++) count[a[i]]++, count[b[i]]++;
    for(int i=1; i<=n; i++) printf("%d\n", count[i]);
    return 0;
}