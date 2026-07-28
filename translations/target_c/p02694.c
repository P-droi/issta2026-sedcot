#include <stdio.h>

int main() {
    long long int x, s = 100;
    scanf("%lld", &x);
    int y;
    for (y = 0; s < x; y++) s = s + s / 100;
    printf("%d", y);
    return 0;
}