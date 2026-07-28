#include <stdio.h>

int main(void){
    int n, i;
    double a, s, b=0;

    scanf("%d\n", &n);

    for(i=0;i<n;i++){
        scanf("%lf", &a);
        b = b + 1 / a;

    }
    s = 1 / b;
    printf("%lf\n", s);

    return 0;
}