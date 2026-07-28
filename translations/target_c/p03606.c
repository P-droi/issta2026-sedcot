#include <stdio.h>

int main(){
    int n, p, q, m=0;
    scanf("%d", &n);

    for(int i=0;i<n;i++){
        scanf("%d %d", &p, &q);
        m+=q-p+1;
    }
    printf("%d", m);
    return 0;
}