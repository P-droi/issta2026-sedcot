#include <stdio.h>
int main(void){
    int n, m, x;
    int a[100+5];
    scanf("%d %d %d", &n, &m, &x);
    for(int i=0; i<m; i++)scanf("%d", &a[i]);
    
    int ans=0;
    while(a[ans]<x)ans++;
    printf("%d\n", ans<m-ans ? ans: m-ans);
    return 0;
}
