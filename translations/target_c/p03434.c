#include <stdio.h>
#include <stdlib.h>
int compare(const void *a,const void *b){
    return *(int*)b-*(int*)a;
}

int main(){
    int n;
    scanf("%d",&n);
    int arr[100];
    for (int i=0; i<n; i++) scanf("%d",&arr[i]);
    qsort(arr,n,4,compare);
    int t = 1,ans = 0;
    for (int i=0; i<n; i++) {
        ans += t*arr[i];
        t *= -1;
    }
    printf("%d",ans);
    return 0;
}