#include <stdio.h>
#include <math.h>

int main()
{
    int a,b;
    scanf("%d%d", &a, &b);
    double num = pow((b-1), (a-1))*(double)b;
    printf("%d", (int)num);

}
